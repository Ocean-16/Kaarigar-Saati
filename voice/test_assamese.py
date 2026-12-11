"""Assamese routing and command behavior; translations still need native review."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import warnings

import numpy as np
import soundfile as sf

from voice import detect_command, normalize_text, speak, transcribe
from voice.normalize import normalization_details, _phrase_pattern
from voice.resources import get_language_pack, get_prompt, language_codes
from voice.speech import UnclearSpeechError


class AssameseTests(unittest.TestCase):
    def test_assamese_can_be_selected_by_name(self):
        self.assertIn("as", language_codes())
        for name in ("as", "as-IN", "Assamese", "অসমীয়া", "অসমীয়া"):
            self.assertEqual(get_language_pack(name)["code"], "as")

    def test_five_commands_and_confirmation(self):
        for phrase, command in [("ফটো তোলক", "capture"), ("আকৌ ফটো তোলক", "retake"),
                                ("অনুমোদন কৰক", "approve"), ("নাকচ কৰক", "reject"),
                                ("মানুহৰ সৈতে কথা পাতিব বিচাৰোঁ", "talk_to_human")]:
            with self.subTest(phrase=phrase):
                result = detect_command(phrase, "as")
                self.assertEqual(result["command"], command)
                self.assertEqual(result["needs_confirmation"], command in ("approve", "reject"))
                self.assertIn("needs_native_review", result["language_review"])

    def test_negation_never_returns_an_action(self):
        for phrase in ("ফটো নুতুলিব", "অনুমোদন নকৰিব", "নাকচ নকৰিব", "আকৌ ফটো নুতুলিব",
                       "ফটো তোলক নহয়", "do not approve"):
            with self.subTest(phrase=phrase):
                result = detect_command(phrase, "as")
                self.assertIsNone(result["command"])
                self.assertEqual(result["reason"], "negated_command")
                self.assertTrue(result["needs_confirmation"])

    def test_question_and_multiple_actions_request_clarification(self):
        for phrase in ("ফটো তোলক?", "অনুমোদন কৰক আৰু নাকচ কৰক"):
            result = detect_command(phrase, "as")
            self.assertIsNone(result["command"])
            self.assertTrue(result["needs_confirmation"])

    def test_politeness_and_english_code_switching(self):
        self.assertEqual(detect_command("অনুগ্ৰহ কৰি ফটো তোলক।", "as")["command"], "capture")
        self.assertEqual(detect_command("অনুগ্রহ কৰি ফটো তোলক।", "as")["command"], "capture")
        self.assertEqual(detect_command("retake", "as")["command"], "retake")

    def test_price_description_and_bare_yes_are_not_commands(self):
        for text in ("এই গামোচাখনৰ দাম ৫০০ টকা।", "হয়", "ঠিক আছে"):
            self.assertIsNone(detect_command(text, "as")["command"])

    def test_craft_terms_and_numbers_remain_unchanged(self):
        text = "মুগা ৰেচম, এৰী ৰেচম, গামোচা, বাঁহ। দাম ৫০০ টকা, ১২টা।"
        self.assertEqual(normalize_text(text, "as"), text)
        detail = normalization_details("পাট", "as")
        self.assertEqual(detail["normalized"], "পাট")
        self.assertTrue(detail["clarifications"][0]["prompt"])
        self.assertFalse(normalization_details("পাট ৰেচম", "as")["clarifications"])
        self.assertTrue(normalization_details("পাট ৰেচম আৰু পাট", "as")["clarifications"])

    def test_assamese_combining_marks_are_not_word_boundaries(self):
        self.assertIsNone(_phrase_pattern("পাট").search("পাটি"))

    def test_assamese_prompts_exist_without_hindi_substitution(self):
        for name in ("unclear_speech", "unclear_command", "confirm_approve", "confirm_reject", "human_handoff"):
            prompt = get_prompt(name, "as")
            self.assertTrue(prompt)
            self.assertNotEqual(prompt, get_prompt(name, "hi"))

    def test_wrong_script_asr_asks_for_new_recording(self):
        buffer = io.BytesIO()
        sf.write(buffer, np.full(1600, 0.2), 16000, format="WAV")
        model = Mock()
        model.transcribe.return_value = ["फोटो लो"]
        with patch("voice.speech._load_model", return_value=model):
            with self.assertRaisesRegex(UnclearSpeechError, "unexpected script"):
                transcribe(buffer.getvalue(), "as")

    def test_tts_uses_explicit_synthetic_reference_for_assamese_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            references = root / "references"
            references.mkdir()
            sf.write(references / "hi.wav", np.full(32000, 0.2), 16000)
            (references / "hi.txt").write_text("हिंदी संदर्भ", encoding="utf-8")
            model = Mock()
            def synthesize(**kwargs):
                self.assertEqual(kwargs["text"], "ফটো তোলক")
                self.assertEqual(Path(kwargs["prompt_wav"]).name, "hi.wav")
                Path(kwargs["out_path"]).write_bytes(b"test-wav-output")
            model.synthesize.side_effect = synthesize
            with patch("voice.speech._models_dir", return_value=root), patch("voice.speech._load_model", return_value=model):
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    self.assertEqual(speak("ফটো তোলক", "as"), b"test-wav-output")
                    self.assertTrue(any("experimental" in str(item.message) for item in caught))


if __name__ == "__main__":
    unittest.main()
