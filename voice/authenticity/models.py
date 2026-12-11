"""Pinned local research adapters; no inference-time network or automatic downloads."""
from functools import lru_cache
import hashlib
import importlib.util
import json
from pathlib import Path
import threading

import numpy as np

from ..audio import resample_audio
from ..schemas import Assessment, SpeechActivity
from ..speech import _models_dir


class ModelUnavailable(RuntimeError):
    pass


def checked_file(relative):
    root = _models_dir() / "authenticity"
    manifest_path = root / "manifest.json"
    target = root / relative
    if not target.is_file() or not manifest_path.is_file():
        raise ModelUnavailable("Run python -m voice.authenticity.download_models first.")
    manifest = json.loads(manifest_path.read_text())
    expected = manifest.get(relative, {}).get("sha256")
    if not expected or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
        raise ModelUnavailable("Research-model integrity check failed; download again.")
    return target


@lru_cache(maxsize=4)
def onnx_session(kind):
    try:
        import onnxruntime as ort
    except ImportError as error:
        raise ModelUnavailable("Install voice/requirements-authenticity.txt.") from error
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(checked_file(f"{kind}/model.onnx")),
                                sess_options=options, providers=["CPUExecutionProvider"])


class SileroVAD:
    model_id = "silero-vad-446da2ad-16k"

    def analyze(self, samples, sample_rate_hz):
        session = onnx_session("vad")
        audio = resample_audio(samples, sample_rate_hz)
        state = np.zeros((2, 1, 128), dtype="float32")
        context = np.zeros((1, 64), dtype="float32")
        active = []
        for start in range(0, len(audio), 512):
            chunk = audio[start:start + 512]
            if len(chunk) < 512:
                chunk = np.pad(chunk, (0, 512 - len(chunk)))
            inputs = np.concatenate([context, chunk.reshape(1, -1)], axis=1)
            probability, state = session.run(None, {"input": inputs, "state": state,
                                                     "sr": np.array(16000, dtype="int64")})
            context = inputs[:, -64:]
            active.append(float(probability[0, 0]) >= 0.5)
        # Bridge pauses under 160 ms, reject isolated activity under 96 ms.
        runs = []
        for index, flag in enumerate(active):
            if flag:
                start, end = index * 512, min((index + 1) * 512, len(audio))
                if runs and start - runs[-1][1] <= 2560:
                    runs[-1] = (runs[-1][0], end)
                else:
                    runs.append((start, end))
        segments = tuple((max(0, s - 480) / 16000, min(len(audio), e + 480) / 16000)
                         for s, e in runs if e - s >= 1536)
        # Merge padding overlaps so durations cannot double-count.
        merged = []
        for start, end in segments:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        duration = sum(e - s for s, e in merged)
        return SpeechActivity("speech" if merged else "no_speech", self.model_id,
                              tuple(merged), duration)


class WeSpeakerEncoder:
    model_id = "wespeaker-resnet34-lm-f0c48c29"

    def encode(self, samples, sample_rate_hz):
        import torch
        from torchaudio.compliance.kaldi import fbank
        audio = resample_audio(samples, sample_rate_hz)
        if len(audio) < 16000:
            raise ValueError("Use at least one second for a speaker embedding.")
        if len(audio) > 16000 * 30:
            raise ValueError("Use speaker recordings up to 30 seconds.")
        with torch.inference_mode():
            features = fbank(torch.from_numpy(audio.copy()).unsqueeze(0) * 32768,
                             num_mel_bins=80, frame_length=25, frame_shift=10,
                             dither=0, sample_frequency=16000, window_type="hamming",
                             use_energy=False)
            features -= features.mean(dim=0, keepdim=True)
        values = onnx_session("speaker").run(None, {"feats": features.numpy()[None].astype("float32")})[0][0]
        norm = float(np.linalg.norm(values))
        if values.shape != (256,) or not np.isfinite(values).all() or norm <= 0:
            raise ModelUnavailable("The speaker model returned an invalid embedding.")
        return values.astype("float64") / norm


_AASIST_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def aasist_model():
    import torch
    source = checked_file("synthetic/model.py")
    config = json.loads(checked_file("synthetic/config.json").read_text())["model_config"]
    spec = importlib.util.spec_from_file_location("kaarigar_pinned_aasist", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with torch.random.fork_rng():
        model = module.Model(config)
    model.load_state_dict(torch.load(checked_file("synthetic/weights.pth"), map_location="cpu", weights_only=True))
    torch.set_num_threads(4)
    return model.eval()


class AASISTDetector:
    model_id = "aasist-asvspoof2019-la-a04c9863"

    def score(self, samples, sample_rate_hz):
        """Mean bona-fide logit across windows, not a calibrated probability."""
        import torch
        audio = resample_audio(samples, sample_rate_hz)
        if len(audio) < 16000:
            raise ValueError("Anti-spoofing needs at least one second of audio.")
        length = 64600
        starts = list(range(0, max(1, len(audio) - length + 1), length))
        if len(audio) > length and starts[-1] + length < len(audio):
            starts.append(len(audio) - length)
        scores = []
        with _AASIST_LOCK, torch.inference_mode():
            model = aasist_model()
            for start in starts:
                chunk = audio[start:start + length]
                # Official baseline repeats short utterances; report this in docs.
                if len(chunk) < length:
                    chunk = np.tile(chunk, int(np.ceil(length / len(chunk))))[:length]
                _, logits = model(torch.from_numpy(chunk.copy()).unsqueeze(0))
                scores.append(float(logits[0, 1]))
        if not np.isfinite(scores).all():
            raise ModelUnavailable("Anti-spoofing returned an invalid score.")
        return float(np.mean(scores))
