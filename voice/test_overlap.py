"""Segmentation boundaries and pipeline safety; neural quality is evaluated separately."""
import unittest
from unittest.mock import patch
import numpy as np

from voice.authenticity.models import ModelUnavailable
from voice.authenticity.overlap import OverlapDetector, _overlap_regions


class OverlapTests(unittest.TestCase):
    def test_pair_classes_and_minimum_run(self):
        logits = np.zeros((100, 7))
        logits[:, 1] = 1
        logits[20:50, 4] = 2
        logits[80:81, 6] = 2
        self.assertEqual(_overlap_regions(logits, 10), [(2, 5)])

    def test_single_local_speakers_are_not_overlap(self):
        logits = np.zeros((100, 7));logits[:50, 1] = 2;logits[50:, 3] = 2
        self.assertFalse(_overlap_regions(logits, 10))

    def test_bad_logits_are_not_a_clear_recording(self):
        for values in (np.zeros((100, 3)), np.zeros((0, 7)), np.full((100, 7), np.nan)):
            with self.assertRaises(ModelUnavailable): _overlap_regions(values, 10)

    def test_padding_is_excluded_and_windows_merge(self):
        class Session:
            def run(self, _, inputs):
                self.assert_shape = inputs['input_values'].shape
                output = np.zeros((1, 1000, 7));output[:, :, 4] = 1
                return [output]
        session = Session()
        with patch('voice.authenticity.overlap.onnx_session', return_value=session):
            short = OverlapDetector().analyze(np.zeros(16000), 16000)
            self.assertEqual(short.overlap_duration_seconds, 1)
            self.assertEqual(session.assert_shape, (1, 1, 160000))
            long = OverlapDetector().analyze(np.zeros(21 * 16000), 16000)
            self.assertEqual(long.segments, ((0, 21),))
            self.assertEqual(long.overlap_duration_seconds, 21)


if __name__ == '__main__': unittest.main()
