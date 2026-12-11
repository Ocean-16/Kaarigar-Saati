"""Frequency summaries for analysis, not identity or authenticity decisions."""

import numpy as np
from scipy.signal import stft

from .preprocessing import measure_audio_quality
from .schemas import SpectralFeatures


def extract_spectral_features(samples, sample_rate_hz):
    """Analyze normalized mono audio using a 25 ms window and 10 ms hop."""
    quality = measure_audio_quality(samples, sample_rate_hz)
    rate = quality.sample_rate_hz

    if quality.channels != 1:
        raise ValueError("Spectral analysis requires mono audio.")
    if not 8000 <= rate <= 96000:
        raise ValueError("Use a sample rate between 8000 and 96000 Hz.")
    if quality.duration_seconds > 60:
        raise ValueError("Use recordings no longer than 60 seconds.")

    window = round(rate * 0.025)
    hop = round(rate * 0.010)
    audio = np.asarray(samples, dtype=np.float64).reshape(-1)

    if len(audio) < window:
        raise ValueError("Use at least 25 milliseconds of audio.")

    # Remove the constant offset for spectral measurements.
    audio = audio - np.mean(audio)
    fft_power = np.abs(np.fft.rfft(audio * np.hanning(len(audio)))) ** 2
    frequencies = np.fft.rfftfreq(len(audio), d=1 / rate)
    total_power = float(fft_power.sum())

    peak_hz = None
    centroid_hz = None
    if total_power > 1e-20:
        peak_hz = float(frequencies[np.argmax(fft_power)])
        centroid_hz = float(np.sum(frequencies * fft_power) / total_power)

    _, _, frames = stft(
        audio,
        fs=rate,
        window="hann",
        nperseg=window,
        noverlap=window - hop,
        boundary=None,
        padded=False,
    )

    power = np.abs(frames) ** 2
    arithmetic_mean = power.mean(axis=0)
    active = arithmetic_mean > 1e-12
    flatness = None

    if np.any(active):
        selected = power[:, active]
        floor = np.finfo(np.float64).tiny
        geometric_mean = np.exp(np.mean(np.log(np.maximum(selected, floor)), axis=0))
        ratios = geometric_mean / arithmetic_mean[active]
        flatness = float(np.mean(np.clip(ratios, 0, 1)))

    return SpectralFeatures(
        sample_rate_hz=rate,
        fft_peak_hz=peak_hz,
        spectral_centroid_hz=centroid_hz,
        mean_spectral_flatness=flatness,
        stft_frame_count=frames.shape[1],
        stft_window_samples=window,
        stft_hop_samples=hop,
    )
