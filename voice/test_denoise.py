"""Synthetic noise-reduction checks; real speech evaluation is separate."""

import unittest
import numpy as np

from voice.denoise import reduce_stationary_noise


class NoiseReductionTests(unittest.TestCase):
    def setUp(self):
        self.rate = 16000
        rng = np.random.default_rng(42)
        time = np.arange(self.rate) / self.rate
        self.clean = (
            0.25 * np.sin(2 * np.pi * 440 * time)
            + 0.1 * np.sin(2 * np.pi * 880 * time)
        )
        self.audio = self.clean + rng.normal(0, 0.04, self.rate)
        self.reference = rng.normal(0, 0.04, self.rate // 2)

    def test_reduces_error_without_modifying_inputs(self):
        original = self.audio.copy()
        reference_copy = self.reference.copy()
        output, info = reduce_stationary_noise(
            self.audio, self.rate, self.reference
        )

        before = np.mean((self.audio - self.clean) ** 2)
        after = np.mean((output - self.clean) ** 2)
        self.assertLess(after, before * 0.8)
        self.assertEqual(len(output), len(self.audio))
        self.assertTrue(np.isfinite(output).all())
        self.assertLessEqual(np.max(np.abs(output)), 1.0)
        np.testing.assert_array_equal(self.audio, original)
        np.testing.assert_array_equal(self.reference, reference_copy)
        self.assertTrue(info.applied)
        self.assertEqual(info.reference_duration_seconds, 0.5)

    def test_skip_cases_preserve_audio(self):
        cases = [
            ({}, "no_noise_reference"),
            ({"strength": 0}, "disabled"),
            ({"noise_reference": np.zeros(8000)}, "silent_noise_reference"),
        ]
        for options, reason in cases:
            with self.subTest(reason=reason):
                output, info = reduce_stationary_noise(
                    self.audio, self.rate, **options
                )
                np.testing.assert_array_equal(output, self.audio)
                self.assertFalse(np.shares_memory(output, self.audio))
                self.assertFalse(info.applied)
                self.assertEqual(info.reason, reason)

    def test_silent_input_stays_silent(self):
        output, _ = reduce_stationary_noise(
            np.zeros(self.rate), self.rate, self.reference
        )
        np.testing.assert_array_equal(output, np.zeros(self.rate))

    def test_partial_frames_and_other_sample_rates(self):
        for rate in (22050, 48000):
            with self.subTest(rate=rate):
                audio = np.full(rate + 37, 0.2)
                reference = np.random.default_rng(10).uniform(
                    -0.04, 0.04, rate // 2
                )
                output, _ = reduce_stationary_noise(audio, rate, reference)
                self.assertEqual(len(output), len(audio))
                self.assertTrue(np.isfinite(output).all())

    def test_invalid_strength(self):
        for strength in (-0.1, 1.1, float("nan"), True):
            with self.subTest(strength=strength):
                with self.assertRaises(ValueError):
                    reduce_stationary_noise(
                        self.audio, self.rate, self.reference,
                        strength=strength,
                    )

    def test_invalid_reference(self):
        for reference in (
            np.zeros(100),
            np.zeros(self.rate * 11),
            np.zeros((8000, 2)),
            np.array([float("nan")] * 8000),
        ):
            with self.subTest(shape=reference.shape):
                with self.assertRaises(ValueError):
                    reduce_stationary_noise(self.audio, self.rate, reference)


if __name__ == "__main__":
    unittest.main()
