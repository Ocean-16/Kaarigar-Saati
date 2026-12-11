"""Spectral checks using known signals, not human authenticity claims."""

import unittest
import numpy as np

from voice.features import extract_spectral_features


def tone(rate=16000, offset=0):
    time = np.arange(rate) / rate
    return offset + 0.5 * np.sin(2 * np.pi * 440 * time)


class SpectralFeatureTests(unittest.TestCase):
    def test_known_frequency_and_frame_dimensions(self):
        result = extract_spectral_features(tone(), 16000)
        self.assertAlmostEqual(result.fft_peak_hz, 440, delta=1)
        self.assertAlmostEqual(result.spectral_centroid_hz, 440, delta=1)
        self.assertEqual(result.stft_window_samples, 400)
        self.assertEqual(result.stft_hop_samples, 160)
        self.assertEqual(result.stft_frame_count, 98)

    def test_constant_offset_does_not_shift_frequency(self):
        result = extract_spectral_features(tone(offset=0.2), 16000)
        self.assertAlmostEqual(result.fft_peak_hz, 440, delta=1)

    def test_silence_has_no_meaningful_frequency(self):
        result = extract_spectral_features(np.zeros(16000), 16000)
        self.assertIsNone(result.fft_peak_hz)
        self.assertIsNone(result.spectral_centroid_hz)
        self.assertIsNone(result.mean_spectral_flatness)

    def test_noise_is_spectrally_flatter_than_tone(self):
        noise = np.random.default_rng(7).uniform(-0.25, 0.25, 16000)
        noise_result = extract_spectral_features(noise, 16000)
        tone_result = extract_spectral_features(tone(), 16000)
        self.assertGreater(noise_result.mean_spectral_flatness, 0.2)
        self.assertLessEqual(noise_result.mean_spectral_flatness, 1.0)
        self.assertLess(
            tone_result.mean_spectral_flatness,
            noise_result.mean_spectral_flatness,
        )

    def test_other_sample_rates(self):
        for rate, window, hop in [(8000, 200, 80), (48000, 1200, 480)]:
            with self.subTest(rate=rate):
                result = extract_spectral_features(tone(rate), rate)
                self.assertAlmostEqual(result.fft_peak_hz, 440, delta=1)
                self.assertEqual(result.stft_window_samples, window)
                self.assertEqual(result.stft_hop_samples, hop)

    def test_invalid_analysis_inputs(self):
        cases = [
            (np.zeros(100), 16000),
            (np.zeros((16000, 2)), 16000),
            (np.zeros(1000), 1000),
            (np.zeros(192000), 192000),
            (np.zeros(16000 * 61), 16000),
        ]
        for samples, rate in cases:
            with self.subTest(shape=samples.shape, rate=rate):
                with self.assertRaises(ValueError):
                    extract_spectral_features(samples, rate)


if __name__ == "__main__":
    unittest.main()
