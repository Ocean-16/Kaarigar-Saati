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


def _whisper_result(values, rate, config):
    import numpy as np
    from scipy.signal import resample_poly

    if rate != 16000:
        divisor = math.gcd(rate, 16000)
        values = resample_poly(values, 16000 // divisor, rate // divisor)
    with _LOCK:
        result = _whisper_model(config["asr_model"]).transcribe(
            values.astype(np.float32), language=config["asr_language"], task="transcribe",
            fp16=False, temperature=0, condition_on_previous_text=False,
            beam_size=config.get("beam_size", 1 if config.get("asr_language") == "en" else 5),
            initial_prompt=config.get("asr_prompt"), verbose=None,
        )
    text = result.get("text", "").strip()
    if not text:
        raise UnclearSpeechError("Speech was unclear. Please record again.")
    if any(segment.get("compression_ratio", 0) > 2.4 for segment in result.get("segments", [])):
        raise UnclearSpeechError("Recognition was repetitive or unclear. Please record again.")
    return {"text": text, "detected_language": result.get("language") if config["asr_language"] is None else None,
            "provider": "whisper-" + config["asr_model"]}


def _transcribe_whisper(values, rate, config):
    return _whisper_result(values, rate, config)["text"]


def transcribe_details(audio, language, *, mixed_language=False, cross_check=False, purpose="conversation"):
    """Transcribe a path or encoded audio bytes; never invent a confidence score."""
    pack = get_language_pack(language)
    config = pack.get("speech", {})
    if purpose not in ("conversation", "challenge"):
        raise ValueError("Choose conversation or challenge recognition.")
    if purpose == "challenge":
        config = {**config, "asr_prompt": {
            "en": "A spoken digit sequence. Digits: zero, one, two, three, four, five, six, seven, eight, nine.",
            "hi": "अलग-अलग बोले गए अंक: शून्य, एक, दो, तीन, चार, पाँच, छह, सात, आठ, नौ।",
            "as": "এটা অংকৰ ক্ৰম।",
        }.get(pack["code"])}
    provider = config.get("asr")
    if provider not in ("sravaani", "whisper"):
        raise VoiceSetupError("This language pack needs a supported speech-recognition provider.")
    values, rate = _read_audio(audio)
    if mixed_language and pack["code"] in ("en", "hi"):
        if not cross_check:
            # SraVaani is multilingual. One pass is suitable for interactive
            # English/Hindi speech; readback keeps prices/details reviewable.
            primary = transcribe_details(audio, "hi", purpose=purpose)
            return {**primary, "recognition_mode": "single_pass_mixed",
                    "cross_check_performed": False, "requires_readback": True,
                    "alternatives": [], "disagreement": None}
        # Use multilingual decoding instead of forcing English-only output.
        result = _whisper_result(values, rate, {**config, "asr_model": "small", "asr_language": None})
        if result["detected_language"] not in ("en", "hi"):
            raise UnclearSpeechError("The primary language was unclear. Select English or Hindi and retry.")
        primary = transcribe_details(audio, language, mixed_language=False, purpose=purpose)
        automatic = result
        # Keep the selected Hindi recognizer as primary and expose the independent
        # multilingual decode for review. Never choose a transcript using a made-up confidence.
        result = primary if pack["code"] == "hi" else automatic
        alternative = automatic if pack["code"] == "hi" else primary
        from .evaluation import metric_text
        return {**result, "cross_check_performed": True, "alternatives": [alternative],
                "disagreement": metric_text(result["text"]) != metric_text(alternative["text"])}
    if provider == "whisper":
        return _whisper_result(values, rate, config)
    from .audio import resample_audio
    import torch
    with _LOCK, torch.inference_mode():
        model = _load_model("asr")
        # The pinned SraVaani API accepts arrays at its configured sample rate.
        # Avoid a temporary WAV plus a second decode/resample on each request.
        results = model.transcribe([resample_audio(values, rate, 16000)], batch_size=1)
    text = results[0].strip() if results else ""
    if config.get("fallback", {}).get("asr") == "whisper" and (
        not text or _unexpected_script(text, config.get("expected_scripts", []))
    ):
        return _whisper_result(values, rate, {**config, **config["fallback"]})
    if not text:
        raise UnclearSpeechError("Speech was unclear. Please record again.")
    if _unexpected_script(text, config.get("expected_scripts", [])):
        raise UnclearSpeechError("Speech was recognized in an unexpected script. Please record again.")
    return {"text": text, "provider": "sravaani", "detected_language": None}


def transcribe(audio, language, *, mixed_language=False, cross_check=False):
    """Backward-compatible text result; mixed mode is opt-in for English/Hindi."""
    return transcribe_details(audio, language, mixed_language=mixed_language, cross_check=cross_check)["text"]


def warmup_speech(languages=("en", "hi"), *, include_tts=True, prime=False):
    """Load local model code at startup, before dispatching request threads.

    Preload TTS before ASR to avoid lazy vendor imports after threaded decoding.
    No network requests or user-audio processing are performed.
    """
    packs = [get_language_pack(language) for language in languages]
    loaded = set()
    with _LOCK:
        if include_tts:
            _load_model("tts")
            loaded.add("dhvaani")
        for pack in packs:
            config = pack["speech"]
            if config["asr"] == "whisper":
                _whisper_model(config["asr_model"])
                loaded.add("whisper-" + config["asr_model"])
            else:
                _load_model("asr")
                loaded.add("sravaani")
            if config.get("fallback", {}).get("asr") == "whisper":
                name = config["fallback"]["asr_model"]
                _whisper_model(name)
                loaded.add("whisper-" + name)
        if prime:
            # Exercise lazy encoder/decoder paths on existing synthetic fixtures
            # before the first user request. Never generate a user profile here.
            primed = set()
            for pack in packs:
                config = pack["speech"]
                provider = config["asr"]
                key = provider + config.get("asr_model", "")
                if key in primed:
                    continue
                reference = _models_dir() / "references" / ("en.wav" if provider == "whisper" else "hi.wav")
                if reference.is_file():
                    values, rate = _read_audio(reference)
                    if provider == "whisper":
                        _whisper_result(values, rate, config)
                    else:
                        from .audio import resample_audio
                        import torch
                        with torch.inference_mode():
                            _load_model("asr").transcribe([resample_audio(values, rate)], batch_size=1)
                    primed.add(key)
    return tuple(sorted(loaded))


def speak(text, language, *, quality="balanced", provider=None):
    """Generate local WAV bytes using a reference in .models/references/."""
    pack = get_language_pack(language)
    code = pack["code"]
    if quality not in ("balanced", "fast"):
        raise ValueError("Choose balanced or fast speech generation.")
    steps = 16 if quality == "balanced" else 8
    selected_provider = provider or pack.get("speech", {}).get("tts")
    if selected_provider not in ("dhvaani", "mms"):
        raise VoiceSetupError("This language pack needs a supported speech-generation provider.")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text must not be empty.")
    if len(text) > 500:
        raise ValueError("Keep each spoken reply below 500 characters.")
    if selected_provider == "mms":
        from .mms import synthesize_mms
        return synthesize_mms(text.strip(), code)
    root = _models_dir()
    reference_code = language_code(pack["speech"].get("tts_reference", code))
    reference = root / "references" / f"{reference_code}.wav"
    transcript = reference.with_suffix(".txt")
    if not reference.is_file() or not transcript.is_file():
        raise VoiceSetupError(f"Add {reference.name} and {transcript.name} to .models/references/ using a voice you have permission to use.")
    prompt = transcript.read_text(encoding="utf-8").strip()
    if not prompt:
        raise VoiceSetupError("The reference recording needs its exact transcript.")
    from .response_cache import read_cached, static_prompt_path, write_cached
    cache_path = static_prompt_path(root, text.strip(), pack, reference, transcript, num_steps=steps)
    cached = read_cached(cache_path)
    if cached is not None:
        return cached
    values, rate = _read_audio(reference)
    if not 1 <= len(values) / rate <= 12:
        raise VoiceSetupError("Use a clean reference recording between 1 and 12 seconds.")
    if pack.get("speech", {}).get("tts_experimental"):
        warnings.warn(f"{pack['name']} speech generation is experimental and needs native-speaker review.", stacklevel=2)
    with _LOCK, tempfile.TemporaryDirectory(prefix="kaarigar-tts-") as temp:
        target = Path(temp) / "reply.wav"
        _load_model("tts").synthesize(
            text=text.strip(), prompt_wav=str(reference), prompt_text=prompt,
            out_path=str(target), num_step=steps,
        )
        output = target.read_bytes()
        write_cached(cache_path, output)
        return output


def warmup_responses(languages=("en", "hi", "as"),
                     prompts=("greeting", "describe_product", "unclear_speech", "multiple_speakers")):
    """Prepare fixed prompts once at deployment; cache contains no user speech."""
    completed = []
    for language in languages:
        pack = get_language_pack(language)
        for name in prompts:
            text = pack.get("prompts", {}).get(name)
            if text and "{" not in text:
                speak(text, language)
                completed.append((pack["code"], name))
    return tuple(completed)
