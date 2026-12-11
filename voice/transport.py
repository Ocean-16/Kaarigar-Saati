"""Prepare compact audio locally; never makes a network request or deletes input."""
from dataclasses import dataclass

from .audio import decode_audio, encode_audio, mono_for_processing, resample_audio


@dataclass(frozen=True)
class PreparedUpload:
    audio: bytes
    content_type: str
    sample_rate_hz: int
    duration_seconds: float
    original_sample_rate_hz: int
    original_channels: int
    warnings: tuple[str, ...]


def prepare_upload(audio, *, format="FLAC"):
    """16 kHz mono transport. Preserve the original separately when permitted.

    FLAC is lossless relative to this resampled PCM16 waveform. Resampling is
    not lossless relative to the original high-rate recording; report it.
    """
    decoded = decode_audio(audio)
    samples, warnings = mono_for_processing(decoded)
    compact = resample_audio(samples, decoded.sample_rate_hz, 16000)
    data = encode_audio(compact, 16000, format=format)
    return PreparedUpload(data, "audio/flac" if format == "FLAC" else "audio/wav", 16000,
                          len(compact) / 16000, decoded.sample_rate_hz,
                          decoded.samples.shape[1], warnings)
