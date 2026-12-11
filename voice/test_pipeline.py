"""Backend contract/control-flow tests. Model inference is tested separately."""
import json
import unittest
import numpy as np

from voice.audio import encode_audio, decode_audio, mono_for_processing
from voice.pipeline import VoiceProcessor
from voice.schemas import ChallengeSpec, SpeechActivity
from voice.authenticity.models import ModelUnavailable
from voice.test_authenticity import FakeEncoder, FakeVAD


class FakeDetector:
    model_id = "test-double"
    def score(self, audio, rate): return -0.5


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.audio = encode_audio(np.sin(2 * np.pi * 300 * np.arange(32000) / 16000) * 0.2, 16000)
        self.calls = []

    def processor(self, text="Take a photo.", vad=None):
        def recognize(audio, language, **options):
            self.calls.append((language, options))
            return {"text": text, "provider": "test-double", "detected_language": None}
        return VoiceProcessor(recognizer=recognize, vad=vad or FakeVAD(), speaker_encoder=FakeEncoder(),
                              synthetic_detector=FakeDetector(), acoustic_replay_detector=FakeDetector())

    def test_combined_json_contract(self):
        result = self.processor().process(self.audio, "en")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.command["command"], "capture")
        self.assertIsNone(result.language.detected)
        self.assertEqual(result.language.observed_scripts, ("LATIN",))
        self.assertIsNotNone(result.quality.speech_duration_seconds)
        self.assertEqual(result.authenticity.synthetic_voice.status, "uncalibrated")
        payload = json.dumps(result.to_dict(), allow_nan=False)
        self.assertNotIn('"embedding"', payload)
        self.assertNotIn('"samples"', payload)
        self.assertIn("transcribe", result.timings_ms)

    def test_approval_is_confirmation_not_recording_failure(self):
        result = self.processor("I approve").process(self.audio, "en", assess_authenticity=False)
        self.assertEqual(result.status, "needs_confirmation")
        self.assertTrue(result.command["needs_confirmation"])

    def test_silence_and_bad_audio_never_call_recognizer(self):
        processor = self.processor()
        for audio in (encode_audio(np.zeros(16000), 16000), b"corrupt"):
            result = processor.process(audio, "en")
            self.assertEqual(result.status, "retry")
            self.assertIsNone(result.transcript)
        self.assertFalse(self.calls)

    def test_non_speech_prevents_hallucinated_command(self):
        class NoSpeech:
            def analyze(self, audio, rate): return SpeechActivity("no_speech", "test-double", (), 0)
        result = self.processor(vad=NoSpeech()).process(self.audio, "en")
        self.assertEqual(result.status, "retry")
        self.assertFalse(self.calls)

    def test_missing_optional_vad_is_visible(self):
        class Missing:
            def analyze(self, audio, rate): raise ModelUnavailable("not installed")
        result = self.processor(vad=Missing()).process(self.audio, "en", assess_authenticity=False)
        self.assertEqual(result.status, "ok")
        self.assertTrue(result.warnings)
        self.assertIsNone(result.quality.speech_duration_seconds)

    def test_challenge_matches_and_repeat_is_flagged(self):
        processor = self.processor("zero seven two nine")
        options = dict(challenge=ChallengeSpec("id", "0729", 100, 160), subject_id="person", now=120)
        first = processor.process(self.audio, "en", **options)
        second = processor.process(self.audio, "en", **options)
        self.assertTrue(first.challenge.matched)
        self.assertEqual(second.authenticity.replay.status, "exact_audio_reuse")
        self.assertTrue(second.authenticity.supplementary_only)

    def test_mismatch_and_expiry_require_retry(self):
        processor = self.processor("1111")
        challenge = ChallengeSpec("id", "0729", 100, 160)
        self.assertEqual(processor.process(self.audio, "en", challenge=challenge, now=120).status, "retry")
        self.assertEqual(processor.process(self.audio, "en", challenge=challenge, now=160).challenge.status, "expired")

    def test_differing_stereo_channels_are_not_silently_mixed(self):
        time = np.arange(32000) / 16000
        stereo = np.column_stack((0.2 * np.sin(2 * np.pi * 300 * time), 0.2 * np.sin(2 * np.pi * 600 * time)))
        result = self.processor().process(encode_audio(stereo, 16000), "en")
        self.assertEqual(result.status, "retry")
        self.assertFalse(self.calls)

    def test_noise_reference_and_mixed_mode_are_explicit(self):
        reference = encode_audio(np.random.default_rng(7).uniform(-0.01, 0.01, 8000), 16000)
        class BackgroundAware(FakeVAD):
            def analyze(self, samples, rate):
                if len(samples) == 8000: return SpeechActivity("no_speech", "test-double", (), 0)
                return super().analyze(samples, rate)
        result = self.processor(vad=BackgroundAware()).process(self.audio, "hi", noise_reference=reference, mixed_language=True, assess_authenticity=False)
        self.assertTrue(result.noise_reduction.applied)
        self.assertTrue(self.calls[0][1]["mixed_language"])

    def test_speech_is_not_used_as_background_noise(self):
        result = self.processor().process(self.audio, "en", noise_reference=self.audio, assess_authenticity=False)
        self.assertEqual(result.status, "retry")
        self.assertFalse(self.calls)

    def test_mixed_hindi_primary_uses_hindi_commands(self):
        processor = self.processor()
        processor.recognizer = lambda *args, **kwargs: {"text": "फोटो लो", "detected_language": "hi"}
        result = processor.process(self.audio, "en", mixed_language=True, assess_authenticity=False)
        self.assertEqual(result.command["command"], "capture")
        self.assertEqual(result.language.requested, "en")
        self.assertEqual(result.language.detected, "hi")

    def test_recognizer_disagreement_is_preserved_for_review(self):
        processor = self.processor()
        processor.recognizer = lambda *args, **kwargs: {"text": "बांस की टोकरी पाँच सौ रुपये", "detected_language": None,
                                                       "alternatives": [{"text": "बांस की टोकरी पचास रुपये"}], "disagreement": True}
        result = processor.process(self.audio, "hi", mixed_language=True, assess_authenticity=False)
        self.assertEqual(result.status, "needs_confirmation")
        self.assertTrue(result.recognition["alternatives"])
        self.assertTrue(result.warnings)

    def test_optional_model_failure_is_not_a_positive_assessment(self):
        class Broken:
            model_id = "broken"
            def score(self, audio, rate): raise RuntimeError("failed")
        processor = self.processor()
        processor.synthetic_detector = Broken()
        result = processor.process(self.audio, "en")
        self.assertEqual(result.authenticity.synthetic_voice.status, "unavailable")

    def test_flac_transport_is_supported(self):
        decoded = decode_audio(self.audio)
        mono, _ = mono_for_processing(decoded)
        result = self.processor().process(encode_audio(mono, 16000, format="FLAC"), "en")
        self.assertEqual(result.status, "ok")


if __name__ == "__main__":
    unittest.main()
