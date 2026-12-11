"""Audio measurements used before speech recognition."""

import math
import numpy as np

from .schemas import AudioQuality


def measure_audio_quality(samples, sample_rate_hz):
    """Accept normalized float audio: (frames,) or (frames, channels).

    dBFS values have a -120 dB floor.
    Clipping fraction measures near-full-scale samples, not proven distortion.
    """
    if (
        isinstance(sample_rate_hz, bool)
        or not isinstance(sample_rate_hz, (int, np.integer))
        or sample_rate_hz <= 0
    ):
        raise ValueError("Sample rate must be a positive integer.")

    audio = np.asarray(samples)

    if audio.ndim not in (1, 2) or audio.shape[0] == 0:
        raise ValueError("Use non-empty mono or stereo audio.")

    channels = 1 if audio.ndim == 1 else audio.shape[1]
    if channels not in (1, 2):
        raise ValueError("Use mono or stereo audio.")

    if not np.issubdtype(audio.dtype, np.floating):
        raise ValueError("Audio samples must be normalized floating-point values.")

    audio = audio.astype(np.float64)
    if not np.isfinite(audio).all():
        raise ValueError("Audio contains invalid samples.")

    magnitude = np.abs(audio)
    peak = float(magnitude.max())
    if peak > 1:
        raise ValueError("Audio samples must be between -1 and 1.")

    rms = float(np.sqrt(np.mean(audio ** 2)))
    clipping_fraction = float(np.mean(magnitude >= 0.999))

    issues = []
    if peak == 0:
        issues.append("silence")
    elif rms < 0.0001:
        issues.append("very_quiet")

    if clipping_fraction > 0.01:
        issues.append("possible_clipping")

    return AudioQuality(
        duration_seconds=len(audio) / sample_rate_hz,
        sample_rate_hz=int(sample_rate_hz),
        channels=channels,
        rms_dbfs=20 * math.log10(max(rms, 0.000001)),
        peak_dbfs=20 * math.log10(max(peak, 0.000001)),
        clipping_fraction=clipping_fraction,
        issues=tuple(issues),
    )
