"""Experimental stationary-noise reduction for transcription."""

from numbers import Real

import numpy as np
from scipy.signal import stft, istft

from .preprocessing import measure_audio_quality
from .schemas import NoiseReductionInfo


def reduce_stationary_noise(
    samples, sample_rate_hz, noise_reference=None, *, strength=0.75
):
    """Return (cleaned_mono_audio, info), without modifying input arrays.

    Inputs must be normalized float audio at the same sample rate.
    The reference must contain only background noise, lasting 0.25–10 seconds.
    Keep original recordings separately for authenticity assessment.
    """
    quality = measure_audio_quality(samples, sample_rate_hz)
    rate = quality.sample_rate_hz

    if quality.channels != 1:
        raise ValueError("Noise reduction requires mono audio.")
    if not 8000 <= rate <= 96000:
        raise ValueError("Use a sample rate between 8000 and 96000 Hz.")
    if quality.duration_seconds > 60:
        raise ValueError("Use recordings no longer than 60 seconds.")
    if (
        isinstance(strength, bool)
        or not isinstance(strength, Real)
        or not 0 <= strength <= 1
    ):
        raise ValueError("Strength must be between 0 and 1.")

    audio = np.asarray(samples, dtype=np.float64).reshape(-1)
    window = round(rate * 0.025)
    hop = round(rate * 0.010)

    if len(audio) < window:
        raise ValueError("Use at least 25 milliseconds of audio.")

    def skip(reason, reference_duration=None):
        return audio.copy(), NoiseReductionInfo(
            applied=False,
            method=None,
            reason=reason,
            reference_duration_seconds=reference_duration,
        )

    if strength == 0:
        return skip("disabled")
    if noise_reference is None:
        return skip("no_noise_reference")

    reference_quality = measure_audio_quality(noise_reference, rate)
    if reference_quality.channels != 1:
        raise ValueError("The noise reference must be mono.")
    if not 0.25 <= reference_quality.duration_seconds <= 10:
        raise ValueError("Use a background-only reference of 0.25–10 seconds.")

    noise = np.asarray(noise_reference, dtype=np.float64).reshape(-1)
    if not np.any(noise):
        return skip("silent_noise_reference", reference_quality.duration_seconds)

    settings = dict(
        fs=rate, window="hann", nperseg=window, noverlap=window - hop
    )
    _, _, spectrum = stft(audio, **settings, boundary="zeros", padded=True)
    _, _, reference = stft(noise, **settings, boundary=None, padded=False)

    noise_power = np.mean(np.abs(reference) ** 2, axis=1, keepdims=True)
    signal_power = np.abs(spectrum) ** 2
    gain = np.sqrt(np.maximum(
        1 - strength * noise_power / np.maximum(signal_power, 1e-20),
        0.1 ** 2,
    ))

    _, cleaned = istft(spectrum * gain, **settings, boundary=True)
    cleaned = cleaned[:len(audio)].copy()

    peak = float(np.max(np.abs(cleaned)))
    if peak > 1:
        cleaned /= peak

    return cleaned, NoiseReductionInfo(
        applied=True,
        method="stft_spectral_subtraction",
        reason="processed_with_supplied_noise_reference",
        strength=float(strength),
        reference_duration_seconds=reference_quality.duration_seconds,
    )
