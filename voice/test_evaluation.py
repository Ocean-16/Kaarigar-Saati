import unittest
from voice.evaluation import calibrate_threshold, latency_metrics, transcription_metrics, verification_metrics


class EvaluationTests(unittest.TestCase):
    def test_known_word_edits(self):
        result = transcription_metrics([("take a photo", "take photo"), ("फोटो लो", "फोटो लो")])
        self.assertEqual(result["word_errors"], 1)
        self.assertEqual(result["reference_words"], 5)
        self.assertEqual(result["wer"], 0.2)

    def test_missing_transcript_counts_as_deletion(self):
        result = transcription_metrics([("one two three", "")])
        self.assertEqual(result["wer"], 1)

    def test_empty_reference_is_not_perfect_accuracy(self):
        self.assertIsNone(transcription_metrics([("", "noise")])["wer"])

    def test_inclusive_threshold_and_missing_groups(self):
        result = verification_metrics([0.8, 0.4], [0.6, 0.2], 0.6)
        self.assertEqual(result["far"], 0.5)
        self.assertEqual(result["frr"], 0.5)
        self.assertIsNone(verification_metrics([], [], 0.6)["far"])

    def test_calibration_on_separable_development_scores(self):
        result = calibrate_threshold([0.8, 0.9], [0.1, 0.2])
        self.assertEqual(result["far"], 0)
        self.assertEqual(result["frr"], 0)
        with self.assertRaises(ValueError): calibrate_threshold([0.8], [])

    def test_nonfinite_scores_and_latency_rejected(self):
        with self.assertRaises(ValueError): verification_metrics([float("nan")], [0.1], 0.5)
        with self.assertRaises(ValueError): latency_metrics([-1])
        self.assertIsNone(latency_metrics([])["p95_ms"])
        self.assertEqual(latency_metrics([1, 2, 3])["median_ms"], 2)


if __name__ == "__main__": unittest.main()
