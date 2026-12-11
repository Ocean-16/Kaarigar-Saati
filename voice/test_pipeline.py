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


class FakeOverlap:
    def analyze(self, samples, rate):
        from voice.authenticity.overlap import OverlapResult
        return OverlapResult("no_overlap_flagged", "test-double", 0, len(samples) / rate, ())


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.audio = encode_audio(np.sin(2 * np.pi * 300 * np.arange(32000) / 16000) * 0.2, 16000)
        self.calls = []

    def processor(self, text="Take a photo.", vad=None):
        def recognize(audio, language, **options):
            self.calls.append((language, options))
            return {"text": text, "provider": "test-double", "detected_language": None}
        return VoiceProcessor(recognizer=recognize, vad=vad or FakeVAD(), speaker_encoder=FakeEncoder(),
                              synthetic_detector=FakeDetector(), acoustic_replay_detector=FakeDetector(),
                              overlap_detector=FakeOverlap())

    def test_combined_json_contract(self):
        result = self.processor().process(self.audio, "en", assess_authenticity=True)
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
        options = dict(challenge=ChallengeSpec("id", "0729", 100, 160), subject_id="person", now=120,
                       assess_authenticity=True)
        first = processor.process(self.audio, "en", **options)
        second = processor.process(self.audio, "en", **options)
        self.assertTrue(first.challenge.matched)
        self.assertEqual(second.authenticity.replay.status, "exact_audio_reuse")
        self.assertTrue(second.authenticity.supplementary_only)

    def test_challenge_retry_prompts_explain_the_actual_reason(self):
        challenge = ChallengeSpec("id", "0729", 100, 160)
        cases = [("1111", 120, "mismatch", "did not match"),
                 ("zero seven two nine", 160, "expired", "has expired"),
                 ("hello", 120, "unclear", "understand the code digits"),
                 ("0729", 99, "invalid", "not ready to use")]
        for text, now, status, message in cases:
            with self.subTest(status=status):
                result = self.processor(text).process(self.audio, "en", challenge=challenge,
                                                      now=now, assess_authenticity=False)
                self.assertEqual(result.status, "retry")
                self.assertEqual(result.challenge.status, status)
                self.assertIn(message, result.retry_prompt)
                self.assertNotIn("hear you clearly", result.retry_prompt)

    def test_expired_challenge_prompts_are_translated(self):
        from voice.resources import get_prompt
        challenge = ChallengeSpec("id", "0729", 100, 160)
        for language in ("en", "hi", "as"):
            with self.subTest(language=language):
                result = self.processor("0729").process(self.audio, language, challenge=challenge,
                                                        now=160, assess_authenticity=False)
                self.assertEqual(result.retry_prompt, get_prompt("challenge_expired", language))
                self.assertTrue(result.retry_prompt)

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

    def test_fast_mixed_product_readback_is_preserved(self):
        processor = self.processor()
        processor.recognizer = lambda *args, **kwargs: {'text':'यह basket पाँच सौ रुपये की है',
                                                       'requires_readback':True,'cross_check_performed':False}
        result = processor.process(self.audio,'en',mixed_language=True)
        self.assertEqual(result.status,'needs_confirmation')
        self.assertEqual(result.command['language'],'hi')
        self.assertIsNone(result.language.detected)
        self.assertIn(result.transcript,result.retry_prompt)

    def test_optional_model_failure_is_not_a_positive_assessment(self):
        class Broken:
            model_id = "broken"
            def score(self, audio, rate): raise RuntimeError("failed")
        processor = self.processor()
        processor.synthetic_detector = Broken()
        result = processor.process(self.audio, "en", assess_authenticity=True)
        self.assertEqual(result.authenticity.synthetic_voice.status, "unavailable")

    def test_default_conversation_does_not_request_identity_research(self):
        result = self.processor().process(self.audio, "en")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.authenticity.speaker.status, "not_requested")
        self.assertEqual(result.authenticity.synthetic_voice.status, "not_requested")
        self.assertNotIn("synthetic_voice", result.timings_ms)

    def test_ambiguous_craft_term_gets_a_spoken_clarification(self):
        result = self.processor("পাট").process(self.audio, "as")
        self.assertEqual(result.status, "needs_confirmation")
        self.assertTrue(result.normalization["clarifications"])
        self.assertTrue(result.retry_prompt)
        self.assertEqual(result.normalized_text, "পাট")

    def test_verification_skips_heavy_detectors(self):
        processor = self.processor()
        class MustNotRun:
            def score(self, *args): raise AssertionError("Heavy model ran in verification mode")
            def analyze(self, *args): raise AssertionError("Overlap research ran in verification mode")
        processor.synthetic_detector = processor.acoustic_replay_detector = MustNotRun()
        processor.overlap_detector = MustNotRun()
        result = processor.process(self.audio, "en", assess_authenticity=True, assessment_level="verification")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.authenticity.synthetic_voice.reason, "verification_mode")
        self.assertEqual(result.authenticity.overlapping_speech.reason, "verification_mode")
        self.assertNotIn("speaker_changes", result.timings_ms)
        self.assertNotIn("overlapping_speech", result.timings_ms)

    def test_overlap_requests_one_speaker_before_transcription(self):
        from voice.authenticity.overlap import OverlapResult
        processor = self.processor()
        class Overlap:
            def analyze(self, samples, rate):
                return OverlapResult("possible_overlap", "test-double", 0.5, 2, ((0.5, 1),))
        processor.overlap_detector = Overlap()
        result = processor.process(self.audio, "hi")
        self.assertEqual(result.status, "retry")
        self.assertFalse(self.calls)
        self.assertEqual(result.authenticity.overlapping_speech.status, "possible_overlap")

    def test_endpointing_retains_raw_audio_measurements(self):
        class EndpointVAD:
            def analyze(self, samples, rate):
                return SpeechActivity("speech", "test-double", ((0.5, 1.5),), 1)
        processor = self.processor(vad=EndpointVAD())
        result = processor.process(self.audio, "en")
        self.assertAlmostEqual(result.quality.duration_seconds, 2)
        self.assertAlmostEqual(result.processing["recognition_start_seconds"], 0.35)
        self.assertAlmostEqual(result.processing["recognition_end_seconds"], 1.65)

    def test_flac_transport_is_supported(self):
        decoded = decode_audio(self.audio)
        mono, _ = mono_for_processing(decoded)
        result = self.processor().process(encode_audio(mono, 16000, format="FLAC"), "en")
        self.assertEqual(result.status, "ok")


if __name__ == "__main__":
    unittest.main()
