"""Meaning and confirmation regression tests; no model downloads are needed."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from voice import detect_command, normalize_text
from voice.normalize import normalization_details
from voice.resources import _registry, get_language_pack, get_prompt


class CommandTests(unittest.TestCase):
    def test_five_english_actions(self):
        for phrase, command in [("Take a photo", "capture"), ("Retake", "retake"),
                                ("I approve", "approve"), ("Reject it", "reject"),
                                ("Talk to a human", "talk_to_human")]:
            with self.subTest(phrase=phrase):
                self.assertEqual(detect_command(phrase, "en")["command"], command)

    def test_five_hindi_actions(self):
        for phrase, command in [("फोटो खींचिए", "capture"), ("दोबारा फोटो लो", "retake"),
                                ("मंजूर है", "approve"), ("अस्वीकार करो", "reject"),
                                ("इंसान से बात करनी है", "talk_to_human")]:
            with self.subTest(phrase=phrase):
                self.assertEqual(detect_command(phrase, "hi")["command"], command)

    def test_hindi_nukta_unicode_variants(self):
        for phrase in ("मंज़ूर है", "मंज़ूर है"):
            self.assertEqual(detect_command(phrase, "hi")["command"], "approve")

    def test_polite_phrases_and_punctuation(self):
        self.assertEqual(detect_command("Please take a photo!", "en")["command"], "capture")
        self.assertEqual(detect_command("कृपया फोटो लो जी।", "hi")["command"], "capture")

    def test_negations_never_execute(self):
        phrases = [("don't approve", "en"), ("do not approve", "en"),
                   ("never reject", "en"), ("approve नहीं", "hi"),
                   ("फोटो मत लो", "hi"), ("मत फोटो लो", "hi"),
                   ("मंजूर नहीं है", "hi"), ("approve nahi", "hi"),
                   ("don't take a photo", "hi")]
        for phrase, language in phrases:
            with self.subTest(phrase=phrase):
                self.assertIsNone(detect_command(phrase, language)["command"])

    def test_multiple_actions_need_clarification(self):
        result = detect_command("approve and reject", "en")
        self.assertIsNone(result["command"])
        self.assertTrue(result["needs_confirmation"])
        self.assertEqual(result["reason"], "multiple_commands")

    def test_specific_retake_phrase_is_not_confused_with_capture(self):
        result = detect_command("please take a photo again", "en")
        self.assertEqual(result["command"], "retake")

    def test_negation_inside_hindi_command_needs_clarification(self):
        result = detect_command("फोटो मत लो", "hi")
        self.assertIsNone(result["command"])
        self.assertTrue(result["needs_confirmation"])
        self.assertEqual(result["reason"], "negated_command")

    def test_past_tense_asr_mistake_requests_clarification(self):
        result = detect_command("rejected", "en")
        self.assertIsNone(result["command"])
        self.assertTrue(result["needs_confirmation"])

    def test_recorded_joined_negation_is_not_a_capture(self):
        for phrase in ("फोटो मतलो", "कृपया फोटो मतलो जी", "फोटो मतलो और फोटो लो"):
            with self.subTest(phrase=phrase):
                result = detect_command(phrase, "hi")
                self.assertIsNone(result["command"])
                self.assertTrue(result["needs_confirmation"])
                self.assertEqual(result["reason"], "negated_command")
                self.assertIn("capture", result["candidates"])
                self.assertEqual(result["original"], phrase)

    def test_live_photo_nukta_variants_preserve_negation(self):
        for phrase in ("फ़ोटो मत लो", "फ़ोटो मत लो", "फ़ोटो मतलो", "कृपया फ़ोटो मत लो जी"):
            with self.subTest(phrase=phrase):
                result = detect_command(phrase, "hi")
                self.assertIsNone(result["command"])
                self.assertEqual(result["reason"], "negated_command")
                self.assertTrue(result["needs_confirmation"])
                self.assertIn("capture", result["candidates"])
                self.assertEqual(result["original"], phrase)
        self.assertEqual(detect_command("फ़ोटो लो", "hi")["command"], "capture")
        self.assertEqual(detect_command("दोबारा फ़ोटो लो", "hi")["command"], "retake")

    def test_observed_hindi_spelling_correction_needs_confirmation(self):
        result = detect_command("फोट्तो लो", "hi")
        self.assertEqual(result["original"], "फोट्तो लो")
        self.assertEqual(result["normalized"], "फोटो लो")
        self.assertEqual(result["command"], "capture")
        self.assertTrue(result["needs_confirmation"])
        self.assertEqual(result["prompt"], "क्या आप फोटो लेना चाहते हैं?")

    def test_bhashini_truncated_phrase_only_suggests_a_command(self):
        result = detect_command("फोटो ल", "hi")
        self.assertIsNone(result["command"])
        self.assertEqual(result["candidates"], ["capture"])
        self.assertTrue(result["needs_confirmation"])
        self.assertEqual(result["reason"], "incomplete_phrase")
        self.assertEqual(result["prompt"], "क्या आप फोटो लेना चाहते हैं?")

    def test_correction_does_not_remove_negation(self):
        result = detect_command("फोट्तो मत लो", "hi")
        self.assertEqual(result["normalized"], "फोटो मत लो")
        self.assertIsNone(result["command"])
        self.assertTrue(result["needs_confirmation"])

    def test_approval_and_rejection_always_need_confirmation(self):
        for phrase in ("approve", "reject"):
            self.assertTrue(detect_command(phrase, "en")["needs_confirmation"])

    def test_yes_no_not_standalone_approvals(self):
        for language, phrase in [("en", "yes"), ("en", "no"), ("hi", "हाँ"),
                                 ("hi", "ठीक है"), ("hi", "नहीं")]:
            self.assertIsNone(detect_command(phrase, language)["command"])

    def test_questions_and_future_intent_do_not_execute(self):
        for phrase in ("approve?", "what happens if I approve", "I will approve later",
                       "if I reject this offer", "maybe take a photo"):
            with self.subTest(phrase=phrase):
                result = detect_command(phrase, "en")
                self.assertIsNone(result["command"])
                self.assertTrue(result["needs_confirmation"])

    def test_word_boundaries_prevent_false_commands(self):
        for phrase in ("disapprove", "approved", "rejection", "recapture"):
            self.assertIsNone(detect_command(phrase, "en")["command"])

    def test_ordinary_conversation_not_forced_into_commands(self):
        result = detect_command("This basket costs 500 rupees", "en")
        self.assertEqual(result["status"], "not_command")
        self.assertFalse(result["needs_confirmation"])

    def test_empty_command_asks_for_repeat(self):
        result = detect_command(" ", "hi")
        self.assertEqual(result["status"], "unclear")
        self.assertTrue(result["prompt"])

    def test_marwari_native_support_not_fabricated(self):
        result = detect_command("capture", "mwr")
        self.assertEqual(result["command"], "capture")
        self.assertIn("needs_native_translation", result["language_review"])
        self.assertIsNone(get_prompt("unclear_speech", "mwr"))


class GlossaryTests(unittest.TestCase):
    def test_safe_craft_spelling_variants(self):
        self.assertEqual(normalize_text("hand made terracota", "en"), "handmade terracotta")
        self.assertEqual(normalize_text("बाँस की टोकरी", "hi"), "बांस की टोकरी")

    def test_negation_names_prices_and_quantities_preserved(self):
        raw = "Do NOT approve Meera's hand made basket: ₹500.50, 15 pieces, 10 cm."
        result = normalize_text(raw, "en")
        self.assertEqual(result, raw.replace("hand made", "handmade"))
        self.assertEqual(normalize_text("मंजूर नहीं है। कीमत ₹५००.५० है।", "hi"),
                         "मंजूर नहीं है। कीमत ₹५००.५० है।")

    def test_ambiguous_craft_words_require_review(self):
        result = normalization_details("chicken curry pattern", "en")
        self.assertEqual(result["normalized"], "chicken curry pattern")
        self.assertEqual(result["clarifications"][0]["possible_term"], "chikankari")
        self.assertEqual(normalize_text("कांटा", "hi"), "कांटा")

    def test_no_substring_replacement(self):
        self.assertEqual(normalize_text("terracotaware", "en"), "terracotaware")

    def test_original_transcript_is_retained(self):
        raw = "  hand made\n basket "
        result = normalization_details(raw, "en")
        self.assertEqual(result["original"], raw)
        self.assertEqual(result["normalized"], "handmade basket")
        self.assertTrue(result["changes"])

    def test_resource_copies_cannot_mutate_shared_commands(self):
        pack = get_language_pack("en")
        pack["commands"]["approve"].append("yes")
        self.assertIsNone(detect_command("yes", "en")["command"])

    def test_new_language_resources_do_not_require_parser_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            resources = Path(directory)
            original = Path(__file__).with_name("languages") / "en.json"
            (resources / "en.json").write_bytes(original.read_bytes())
            (resources / "xy.json").write_text(json.dumps({
                "code": "xy", "name": "Test language", "aliases": ["test-language"],
                "commands": {"capture": ["example capture phrase"]},
            }), encoding="utf-8")
            try:
                with patch.dict(os.environ, {"KAARIGAR_LANGUAGE_PACKS_DIR": directory}):
                    _registry.cache_clear()
                    self.assertEqual(detect_command("example capture phrase", "test-language")["command"], "capture")
            finally:
                _registry.cache_clear()


if __name__ == "__main__":
    unittest.main()
