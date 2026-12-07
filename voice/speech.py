"""Local ASR and WAV synthesis. Inference never calls a hosted API.

transcribe(audio, language) returns text. English uses Whisper set to English.
Hindi uses SraVaani with an explicit-Hindi Whisper retry if its script is wrong.
Marwari uses SraVaani's automatic language recognition.
Assamese uses SraVaani with script validation; native speech testing is pending.
Neither route performs translation.
speak(text, language) returns PCM WAV bytes; text must already be translated.
Marwari TTS uses the experimental Rajasthani-capable model and needs native
speaker evaluation, plus a consented reference recording and its transcript.
"""

from functools import lru_cache
import importlib
import io
import math
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unicodedata
import warnings

from .resources import get_language_pack


class VoiceError(RuntimeError):
    """Base error that the conversation layer can turn into a spoken prompt."""


class VoiceSetupError(VoiceError):
    pass


class UnclearSpeechError(VoiceError):
    pass


_LOCK = threading.RLock()


def language_code(language):
    return get_language_pack(language)["code"]


def _models_dir():
    default = Path(__file__).resolve().parents[1] / ".models"
    return Path(os.environ.get("KAARIGAR_MODELS_DIR", default)).expanduser().resolve()


@lru_cache(maxsize=2)
def _whisper_model(model_name):
    if model_name not in ("base.en", "small"):
        raise VoiceSetupError("This Whisper checkpoint has not been configured for local use.")
    checkpoint = _models_dir() / "whisper" / f"{model_name}.pt"
    if not checkpoint.is_file():
        raise VoiceSetupError("Missing local recognition model. Run python -m voice.download_models --model all.")
    os.environ.setdefault("NUMBA_CACHE_DIR", str(_models_dir() / "numba-cache"))
    import torch
    import whisper

    torch.set_num_threads(int(os.environ.get("VOICE_CPU_THREADS", "4")))
    # A local checkpoint path prevents Whisper from downloading during inference.
    return whisper.load_model(str(checkpoint), device="cpu")


@lru_cache(maxsize=2)
def _load_model(kind):
    root = _models_dir()
    folder = root / kind
    required = ("config.json", "modeling_sravaani.py", "model-asr.fp16.ts", "preproc.pt", "tokenizer.model") if kind == "asr" else ("config.json", "model.safetensors", "tokens.txt", "_backend")
    if any(not (folder / name).exists() for name in required):
        raise VoiceSetupError(f"Missing local {kind} files. Run python -m voice.download_models --model all.")
    os.environ.setdefault("HF_MODULES_CACHE", str(root / "hf-modules"))
    import torch
    from transformers import AutoModel

    torch.set_num_threads(int(os.environ.get("VOICE_CPU_THREADS", "4")))
    model = AutoModel.from_pretrained(
        str(folder), trust_remote_code=True, local_files_only=True,
    ).to("cpu").eval()
    if kind == "tts":
        _configure_local_tts(model, root)
    return model


def _configure_local_tts(model, root):
    """Keep vocoder local and use SoundFile for WAV I/O (no TorchCodec/FFmpeg)."""
    import soundfile as sf
    import torch
    import torchaudio

    vocoder = root / "vocoder"
    if not (vocoder / "config.yaml").is_file() or not (vocoder / "pytorch_model.bin").is_file():
        raise VoiceSetupError("Missing local vocoder. Run python -m voice.download_models --model all.")
    backend = importlib.import_module("zipvoice.bin.infer_zipvoice")
    helpers = importlib.import_module("zipvoice.utils.infer")

    def load_audio(path):
        values, rate = sf.read(path, dtype="float32", always_2d=True)
        return torch.from_numpy(values.T.copy()), rate

    def save_audio(path, values, sample_rate):
        sf.write(path, values.detach().cpu().numpy().T, sample_rate, subtype="PCM_16")

    # Replace references inside the pinned vendor modules, not global torchaudio.
    audio_io = SimpleNamespace(load=load_audio, save=save_audio, transforms=torchaudio.transforms)
    backend.torchaudio = audio_io
    helpers.torchaudio = audio_io
    tokenizer = importlib.import_module("zipvoice.tokenizer.tokenizer").SimpleTokenizer
    features = importlib.import_module("zipvoice.utils.feature").VocosFbank
    model._rt = {
        "tokenizer": tokenizer(token_file=str(root / "tts" / "tokens.txt")),
        "feature": features(),
        "vocoder": backend.get_vocoder(str(vocoder)).to("cpu").eval(),
    }


def _read_audio(audio):
    import numpy as np
    import soundfile as sf

    source = io.BytesIO(audio) if isinstance(audio, (bytes, bytearray)) else audio
    if isinstance(audio, (bytes, bytearray)) and len(audio) > 20 * 1024 * 1024:
        raise ValueError("Audio exceeds the 20 MB prototype limit.")
    if isinstance(audio, (str, os.PathLike)) and Path(audio).is_file() and Path(audio).stat().st_size > 20 * 1024 * 1024:
        raise ValueError("Audio exceeds the 20 MB prototype limit.")
    try:
        with sf.SoundFile(source) as stream:
            if not 0 < stream.frames / stream.samplerate <= 60:
                raise ValueError("Use an audio recording between 0 and 60 seconds.")
            if stream.channels not in (1, 2) or stream.samplerate > 96000:
                raise ValueError("Use mono or stereo audio at a sample rate up to 96 kHz.")
            rate = stream.samplerate
            values = stream.read(dtype="float32", always_2d=True).mean(axis=1)
    except (sf.LibsndfileError, OSError, TypeError) as error:
        raise ValueError("Cannot read this audio. Use a WAV or FLAC recording.") from error
    if not np.isfinite(values).all():
        raise ValueError("Audio contains invalid samples.")
    if float(np.sqrt(np.mean(values.astype("float64") ** 2))) < 0.0001:
        raise UnclearSpeechError("No audible speech. Please record again.")
    return values, rate


def _unexpected_script(text, allowed_scripts):
    if not allowed_scripts:
        return False
    return any(unicodedata.category(char).startswith("L") and
               not any(script in unicodedata.name(char, "") for script in allowed_scripts)
               for char in text)


def _transcribe_whisper(values, rate, config):
    import numpy as np
    from scipy.signal import resample_poly

    if rate != 16000:
        divisor = math.gcd(rate, 16000)
        values = resample_poly(values, 16000 // divisor, rate // divisor)
    with _LOCK:
        result = _whisper_model(config["asr_model"]).transcribe(
            values.astype(np.float32), language=config["asr_language"], task="transcribe",
            fp16=False, temperature=0, condition_on_previous_text=False,
            beam_size=5, initial_prompt=config.get("asr_prompt"), verbose=None,
        )
    text = result.get("text", "").strip()
    if not text:
        raise UnclearSpeechError("Speech was unclear. Please record again.")
    if any(segment.get("compression_ratio", 0) > 2.4 for segment in result.get("segments", [])):
        raise UnclearSpeechError("Recognition was repetitive or unclear. Please record again.")
    return text


def transcribe(audio, language):
    """Transcribe a path or encoded audio bytes; never invent a confidence score."""
    pack = get_language_pack(language)
    config = pack.get("speech", {})
    provider = config.get("asr")
    if provider not in ("sravaani", "whisper"):
        raise VoiceSetupError("This language pack needs a supported speech-recognition provider.")
    import soundfile as sf

    values, rate = _read_audio(audio)
    if provider == "whisper":
        return _transcribe_whisper(values, rate, config)
    with _LOCK, tempfile.TemporaryDirectory(prefix="kaarigar-asr-") as temp:
        path = Path(temp) / "input.wav"
        sf.write(path, values, rate, subtype="PCM_16")
        results = _load_model("asr").transcribe(str(path), batch_size=1)
    text = results[0].strip() if results else ""
    if config.get("fallback", {}).get("asr") == "whisper" and (
        not text or _unexpected_script(text, config.get("expected_scripts", []))
    ):
        return _transcribe_whisper(values, rate, {**config, **config["fallback"]})
    if not text:
        raise UnclearSpeechError("Speech was unclear. Please record again.")
    if _unexpected_script(text, config.get("expected_scripts", [])):
        raise UnclearSpeechError("Speech was recognized in an unexpected script. Please record again.")
    return text


def speak(text, language):
    """Generate local WAV bytes using a reference in .models/references/."""
    pack = get_language_pack(language)
    code = pack["code"]
    if pack.get("speech", {}).get("tts") != "dhvaani":
        raise VoiceSetupError("This language pack needs a supported speech-generation provider.")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text must not be empty.")
    if len(text) > 500:
        raise ValueError("Keep each spoken reply below 500 characters.")
    root = _models_dir()
    reference_code = language_code(pack["speech"].get("tts_reference", code))
    reference = root / "references" / f"{reference_code}.wav"
    transcript = reference.with_suffix(".txt")
    if not reference.is_file() or not transcript.is_file():
        raise VoiceSetupError(f"Add {reference.name} and {transcript.name} to .models/references/ using a voice you have permission to use.")
    prompt = transcript.read_text(encoding="utf-8").strip()
    if not prompt:
        raise VoiceSetupError("The reference recording needs its exact transcript.")
    values, rate = _read_audio(reference)
    if not 1 <= len(values) / rate <= 12:
        raise VoiceSetupError("Use a clean reference recording between 1 and 12 seconds.")
    if pack.get("speech", {}).get("tts_experimental"):
        warnings.warn(f"{pack['name']} speech generation is experimental and needs native-speaker review.", stacklevel=2)
    with _LOCK, tempfile.TemporaryDirectory(prefix="kaarigar-tts-") as temp:
        target = Path(temp) / "reply.wav"
        _load_model("tts").synthesize(
            text=text.strip(), prompt_wav=str(reference), prompt_text=prompt,
            out_path=str(target), num_step=16,
        )
        return target.read_bytes()
