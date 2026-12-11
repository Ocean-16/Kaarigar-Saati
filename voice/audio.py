"""Bounded WAV/FLAC decoding and local transport helpers."""
from dataclasses import dataclass
import io
import math
import os
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

MAX_AUDIO_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True)
class DecodedAudio:
    samples: np.ndarray  # (frames, channels); retain for unmodified evidence
    sample_rate_hz: int


def decode_audio(audio):
    if isinstance(audio, (bytes, bytearray)):
        if len(audio) > MAX_AUDIO_BYTES:
            raise ValueError("Audio exceeds the 20 MB prototype limit.")
        source = io.BytesIO(audio)
    elif isinstance(audio, (str, os.PathLike)):
        path = Path(audio)
        if not path.is_file():
            raise ValueError("Cannot read this audio. Use a WAV or FLAC recording.")
        if path.stat().st_size > MAX_AUDIO_BYTES:
            raise ValueError("Audio exceeds the 20 MB prototype limit.")
        source = path
    else:
        raise ValueError("Provide a WAV/FLAC file path or encoded audio bytes.")
    try:
        with sf.SoundFile(source) as stream:
            if not 0 < stream.frames / stream.samplerate <= 60:
                raise ValueError("Use an audio recording between 0 and 60 seconds.")
            if stream.channels not in (1, 2) or stream.samplerate > 96000:
                raise ValueError("Use mono or stereo audio at a sample rate up to 96 kHz.")
            values = stream.read(dtype="float32", always_2d=True)
            rate = stream.samplerate
    except (sf.LibsndfileError, OSError, TypeError) as error:
        raise ValueError("Cannot read this audio. Use a WAV or FLAC recording.") from error
    if not np.isfinite(values).all():
        raise ValueError("Audio contains invalid samples.")
    if np.max(np.abs(values)) > 1:
        raise ValueError("Audio samples must be between -1 and 1.")
    return DecodedAudio(values, rate)


def mono_for_processing(decoded):
    samples = decoded.samples
    if samples.shape[1] == 1:
        return samples[:, 0].copy(), ()
    energies = np.sqrt(np.mean(samples.astype("float64") ** 2, axis=0))
    if min(energies) < 0.0001:
        return samples[:, int(np.argmax(energies))].copy(), ("one_stereo_channel_quiet",)
    if np.allclose(samples[:, 0], samples[:, 1], atol=1e-5):
        return samples.mean(axis=1), ()
    centered = samples - samples.mean(axis=0)
    denominator = float(np.linalg.norm(centered[:, 0]) * np.linalg.norm(centered[:, 1]))
    correlation = float(centered[:, 0] @ centered[:, 1] / denominator) if denominator else 0
    if correlation < 0.7:
        raise ValueError("Stereo channels differ substantially. Record one speaker in mono.")
    return samples.mean(axis=1), ("correlated_stereo_downmix",)


def resample_audio(samples, source_rate, target_rate=16000):
    values = np.asarray(samples, dtype="float32")
    if source_rate == target_rate:
        return values.copy()
    divisor = math.gcd(int(source_rate), int(target_rate))
    result = resample_poly(values, target_rate // divisor, source_rate // divisor)
    # Interpolation can overshoot slightly; attenuate only when necessary.
    peak = float(np.max(np.abs(result)))
    if peak > 1:
        result /= peak
    return result.astype("float32")


def encode_audio(samples, sample_rate_hz, format="WAV"):
    if format not in ("WAV", "FLAC"):
        raise ValueError("Use WAV or FLAC transport.")
    buffer = io.BytesIO()
    sf.write(buffer, samples, sample_rate_hz, format=format, subtype="PCM_16")
    return buffer.getvalue()
