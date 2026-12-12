"""Verify the voice/application boundary without needing model weights or a device."""
from io import BytesIO
import math
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import wave
from unittest.mock import patch

from fastapi.testclient import TestClient
import imageio_ffmpeg
from backend.api import app
from backend.voice_api import MobileVoiceProcessor, Transcript, interpret, languages
from voice.service import VoiceService
from voice.resources import get_language_pack
from voice.normalize import normalize_text
from voice.speech import VoiceSetupError


class VoiceIntegration(unittest.TestCase):
    def test_marketplace_voice_aliases_preserve_other_words_and_numbers(self):
        for language, heard, expected in (
            ("en", "Can I sell 3 bags for ₹450 on Amazon kari garlu?", "Can I sell 3 bags for ₹450 on Amazon Karigar?"),
            ("en", "How to register in Amazon Kari Gauri?", "How to register in Amazon Karigar?"),
            ("en", "How do I register for a Mazen Karigar?", "How do I register for Amazon Karigar?"),
            ("te", "అమెజాన్ కారి గార్లు లో 3 చీరలు ₹450", "Amazon Karigar లో 3 చీరలు ₹450"),
            ("te", "Amazon Kari Gauri lo ela register avvali?", "Amazon Karigar lo ela register avvali?"),
            ("en", "Kari Gauri makes 3 bags.", "Kari Gauri makes 3 bags."),
        ):
            with self.subTest(language=language, heard=heard):
                self.assertEqual(normalize_text(heard, language), expected)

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

    def test_phone_and_browser_audio_flow_through_pipeline_and_keep_confirmation(self):
        sample = BytesIO()
        with wave.open(sample, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(i / 10))) for i in range(16000)))
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "phone.m4a"
            subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-f", "wav", "-i", "pipe:0",
                 "-c:a", "aac", str(clip)], input=sample.getvalue(), capture_output=True, check=True, timeout=12,
            )
            mp4 = clip.read_bytes()
        recordings = {"mp4": mp4}
        for container in ("webm", "ogg"):
            recordings[container] = subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-f", "wav", "-i", "pipe:0",
                 "-c:a", "libopus", "-f", container, "pipe:1"],
                input=sample.getvalue(), capture_output=True, check=True, timeout=12,
            ).stdout

        def recognize(audio, language, **options):
            self.assertEqual(language, "en")
            self.assertTrue(options["mixed_language"])
            self.assertEqual(audio[:4], b"RIFF")
            return {"text": "take a photo", "provider": "test-recognizer", "requires_readback": True}

        with tempfile.TemporaryDirectory() as folder:
            with (patch.dict("os.environ", {"KAARIGAR_DB": str(Path(folder) / "test.db"),
                                          "KAARIGAR_VOICE_PRELOAD": "0"}),
                  patch("backend.api.create_voice_service",
                        return_value=VoiceService(processor=MobileVoiceProcessor(recognizer=recognize))),
                  TestClient(app) as client):
                path = "/voice/transcribe?language=en&mixed_language=true"
                self.assertEqual(client.post(path, content=mp4).status_code, 401)
                owner = client.post("/sessions").json()["token"]
                headers = {"Authorization": f"Bearer {owner}"}
                for container, audio in recordings.items():
                    with self.subTest(container=container):
                        result = client.post(path, content=audio, headers=headers)
                        self.assertEqual(result.status_code, 200, result.text)
                        self.assertEqual(result.json()["status"], "needs_confirmation")
                        self.assertEqual(result.json()["original"], "take a photo")
                        self.assertEqual(result.json()["command_language"], "en")
                        self.assertEqual(result.json()["quality"]["sample_rate_hz"], 16000)
                with patch("voice.service.speak", return_value=sample.getvalue()):
                    reply = client.post("/voice/speak", headers=headers,
                                        json={"language": "en", "text": "Voice test"})
                    self.assertEqual(reply.headers["content-type"], "audio/wav")
                    self.assertEqual(reply.content, sample.getvalue())
                with patch("voice.service.speak", side_effect=VoiceSetupError("missing")):
                    reply = client.post("/voice/speak", headers=headers, json={"language": "te", "text": "Voice test"})
                    self.assertEqual(reply.status_code, 503)
