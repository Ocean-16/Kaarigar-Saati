"""Verify the voice/application boundary without needing model weights or a device."""
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from backend.voice_api import Transcript, interpret, languages, synthesis
from voice.resources import get_language_pack
from voice.speech import VoiceSetupError


class VoiceIntegration(unittest.TestCase):
    def test_all_languages_and_actions(self):
        for entry in languages():
            code = entry["code"]
            commands = get_language_pack("en" if code == "mwr" else code)["commands"]
            for action in ("capture", "retake", "approve", "reject", "talk_to_human"):
                with self.subTest(language=code, action=action):
                    result = interpret(Transcript(text=commands[action][0], language=code))
                    self.assertEqual((result["command"], result["status"]), (action, "matched"))
                    if action in ("approve", "reject"):
                        self.assertTrue(result["needs_confirmation"])

    def test_negative_and_ambiguous_words_have_no_executable_action(self):
        for language, text in (("en", "do not approve"), ("te", "ఆమోదించకు"), ("en", "yes"), ("en", "capture or retake?")):
            result = interpret(Transcript(language=language, text=text))
            self.assertIsNone(result["command"])

    def test_unavailable_synthesis_returns_retryable_error(self):
        with patch("backend.voice_api.speak", side_effect=VoiceSetupError("missing")), self.assertRaises(HTTPException) as error:
            synthesis(Transcript(language="te", text="నమస్కారం"))
        self.assertEqual(error.exception.status_code, 503)
