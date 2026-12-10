"""Regression checks for inputs that must not be sent to the speech models."""
import io
import unittest

import numpy as np
import soundfile as sf

from voice.speech import UnclearSpeechError, _read_audio, _unexpected_script, language_code, speak, transcribe


def wav(samples, rate=16000, subtype="PCM_16"):
    buffer = io.BytesIO()
    sf.write(buffer, samples, rate, format="WAV", subtype=subtype)
    return buffer.getvalue()


class AudioInputTests(unittest.TestCase):
    def test_stereo_voice_is_mixed_to_mono(self):
        source = np.full((1600, 2), 0.2, dtype="float32")
        result, rate = _read_audio(wav(source))
        self.assertEqual(result.shape, (1600,))
        self.assertEqual(rate, 16000)
        self.assertTrue(np.allclose(result, 0.2, atol=0.0001))

    def test_silence_requests_a_new_recording(self):
        with self.assertRaises(UnclearSpeechError):
            transcribe(wav(np.zeros(1600)), "hi")

    def test_corrupt_audio_has_clear_error(self):
        with self.assertRaisesRegex(ValueError, "Cannot read"):
            transcribe(b"not audio", "en")

    def test_empty_audio_rejected(self):
        with self.assertRaisesRegex(ValueError, "60 seconds"):
            _read_audio(wav(np.zeros(0)))

    def test_overlong_audio_rejected(self):
        with self.assertRaisesRegex(ValueError, "60 seconds"):
            _read_audio(wav(np.zeros(61 * 8000), 8000))

    def test_nonfinite_audio_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid samples"):
            _read_audio(wav(np.array([float("nan")] * 1600), subtype="FLOAT"))

    def test_unknown_language_not_silently_replaced(self):
        with self.assertRaises(ValueError):
            transcribe(b"", "unknown-language")

    def test_hindi_wrong_script_triggers_retry(self):
        self.assertTrue(_unexpected_script("ఫోటోలు", ["DEVANAGARI", "LATIN"]))
        self.assertFalse(_unexpected_script("फोटो लो", ["DEVANAGARI", "LATIN"]))
        self.assertFalse(_unexpected_script("नीला cotton कपड़ा ₹500", ["DEVANAGARI", "LATIN"]))

    def test_marwari_is_not_marathi(self):
        self.assertEqual(language_code("Marwadi"), "mwr")
        with self.assertRaises(ValueError):
            language_code("mr")

    def test_empty_tts_text_rejected(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            speak("  ", "hi")

    def test_oversized_tts_text_rejected(self):
        with self.assertRaisesRegex(ValueError, "500"):
            speak("x" * 501, "en")


if __name__ == "__main__":
    unittest.main()
