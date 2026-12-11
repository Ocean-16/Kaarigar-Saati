"""Structured results returned by the voice module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AudioQuality:
    duration_seconds: float
    sample_rate_hz: int
    channels: int
    rms_dbfs: float | None = None
    peak_dbfs: float | None = None
    clipping_fraction: float | None = None
    speech_duration_seconds: float | None = None
    issues: tuple[str, ...] = ()
