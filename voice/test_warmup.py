"""Startup regression checks: no neural model downloads or inference."""
import unittest
from unittest.mock import patch
from voice.speech import warmup_speech


class WarmupTests(unittest.TestCase):
    def test_vendor_tts_initializes_before_request_time_asr(self):
        calls = []
        with patch("voice.speech._load_model", side_effect=lambda kind: calls.append(kind)), patch("voice.speech._whisper_model", side_effect=lambda name: calls.append(name)):
            loaded = warmup_speech()
        self.assertEqual(calls[0], "tts")
        self.assertIn("dhvaani", loaded)
        self.assertIn("whisper-small", loaded)

    def test_recognition_only_and_bad_language_do_not_load_tts(self):
        with patch("voice.speech._load_model") as load, patch("voice.speech._whisper_model"):
            warmup_speech(("en",), include_tts=False)
            load.assert_not_called()
            with self.assertRaises(ValueError): warmup_speech(("unknown",))
            load.assert_not_called()


if __name__ == "__main__": unittest.main()
