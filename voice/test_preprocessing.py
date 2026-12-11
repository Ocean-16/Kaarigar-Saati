"""Tests using synthetic audio with known properties."""

import unittest
import numpy as np

from voice.preprocessing import measure_audio_quality


class AudioQualityTests(unittest.TestCase):
    def test_known_tone(self):
        rate = 16000
        samples = 0.5 * np.sin(2 * np.pi * 440 * np.arange(rate) / rate)
        result = measure_audio_quality(samples, rate)

        self.assertEqual(result.duration_seconds, 1.0)
        self.assertEqual(result.sample_rate_hz, rate)
        self.assertEqual(result.channels, 1)
        self.assertAlmostEqual(result.peak_dbfs, -6.02, places=2)
        self.assertAlmostEqual(result.rms_dbfs, -9.03, places=2)
        self.assertEqual(result.clipping_fraction, 0.0)
        self.assertEqual(result.issues, ())

    def test_silence(self):
        result = measure_audio_quality(np.zeros(16000), 16000)
        self.assertIn("silence", result.issues)
        self.assertEqual(result.rms_dbfs, -120.0)
        self.assertIsNone(result.speech_duration_seconds)

    def test_stereo_duration(self):
        samples = np.full((16000, 2), 0.2)
        result = measure_audio_quality(samples, 16000)
        self.assertEqual(result.channels, 2)
        self.assertEqual(result.duration_seconds, 1.0)

    def test_possible_clipping(self):
        result = measure_audio_quality(np.ones(16000), 16000)
        self.assertEqual(result.clipping_fraction, 1.0)
        self.assertIn("possible_clipping", result.issues)

    def test_invalid_samples(self):
        cases = [
            np.array([], dtype=float),
            np.array([0, 1], dtype=int),
            np.array([float("nan")]),
            np.array([float("inf")]),
            np.array([1.5]),
            np.zeros((100, 3)),
        ]
        for samples in cases:
            with self.subTest(shape=samples.shape):
                with self.assertRaises(ValueError):
                    measure_audio_quality(samples, 16000)

    def test_invalid_sample_rates(self):
        for rate in (0, -1, True, 16000.5):
            with self.subTest(rate=rate):
                with self.assertRaises(ValueError):
                    measure_audio_quality(np.zeros(100), rate)


if __name__ == "__main__":
    unittest.main()
