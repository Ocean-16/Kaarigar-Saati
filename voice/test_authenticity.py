"""Control-flow tests use explicit test doubles, not biometric accuracy claims."""
from dataclasses import replace
import unittest
import numpy as np

from voice.audio import encode_audio
from voice.schemas import SpeechActivity
from voice.authenticity.speaker import ConsentRecord, InMemoryProfiles, ThresholdPolicy, enroll_speaker, verify_speaker
from voice.authenticity.replay import ReplayGuard


class FakeEncoder:
    model_id = "unit-test-double"
    def encode(self, samples, rate):
        values = np.zeros(256)
        values[0] = 1
        return values


class FakeVAD:
    def analyze(self, samples, rate):
        duration = len(samples) / rate
        return SpeechActivity("speech", "test-double", ((0, duration),), duration)


class EnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.consent = ConsentRecord("person", "consent-event", 100, 1000, "v1")
        self.encoder, self.vad = FakeEncoder(), FakeVAD()
        self.samples = np.sin(2 * np.pi * 300 * np.arange(56000) / 16000).astype("float32") * 0.2
        self.clips = [encode_audio(self.samples * gain, 16000) for gain in (1, 0.9, 0.8)]

    def enroll(self, **options):
        return enroll_speaker(self.clips, subject_id="person", consent=options.pop("consent", self.consent),
                              encoder=self.encoder, vad=self.vad, now=120, **options)

    def test_explicit_consent_required(self):
        with self.assertRaises(ValueError): self.enroll(consent=None)
        with self.assertRaises(ValueError): self.enroll(consent=replace(self.consent, subject_id="other"))
        with self.assertRaises(ValueError): self.enroll(consent=replace(self.consent, expires_at=110))

    def test_distinct_clips_required(self):
        for clips in (self.clips[:2], [self.clips[0]] * 3):
            with self.assertRaises(ValueError):
                enroll_speaker(clips, subject_id="person", consent=self.consent, encoder=self.encoder, vad=self.vad, now=120)

    def test_profile_and_uncalibrated_score(self):
        profile = self.enroll()
        result = verify_speaker(self.samples, 16000, profile, subject_id="person", encoder=self.encoder, now=130)
        self.assertEqual(len(profile.embedding), 256)
        self.assertEqual(result.status, "uncalibrated")
        self.assertAlmostEqual(result.score, 1)
        self.assertIsNone(result.threshold)

    def test_subject_model_and_expiry_are_checked(self):
        profile = self.enroll()
        for bad, subject, now in ((profile, "other", 130), (profile, "person", 1000),
                                  (replace(profile, model_id="other"), "person", 130)):
            with self.assertRaises(ValueError):
                verify_speaker(self.samples, 16000, bad, subject_id=subject, encoder=self.encoder, now=now)

    def test_threshold_requires_calibration_record(self):
        profile = self.enroll()
        with self.assertRaises(ValueError):
            verify_speaker(self.samples, 16000, profile, subject_id="person", encoder=self.encoder,
                           policy=ThresholdPolicy(0.7, ""), now=130)
        result = verify_speaker(self.samples, 16000, profile, subject_id="person", encoder=self.encoder,
                                policy=ThresholdPolicy(0.7, "unit-test-policy-not-real-calibration"), now=130)
        self.assertEqual(result.status, "candidate_match")

    def test_revocation_and_ownership(self):
        profile = self.enroll()
        store = InMemoryProfiles()
        store.add(profile)
        self.assertEqual(store.get(profile.profile_id, subject_id="person", now=130), profile)
        with self.assertRaises(ValueError): store.get(profile.profile_id, subject_id="other", now=130)
        store.revoke(subject_id="person")
        with self.assertRaises(ValueError): store.get(profile.profile_id, subject_id="person", now=130)

    def test_no_speech_cannot_enroll(self):
        class NoSpeech:
            def analyze(self, samples, rate): return SpeechActivity("no_speech", "test-double", (), 0)
        with self.assertRaises(ValueError):
            enroll_speaker(self.clips, subject_id="person", consent=self.consent, encoder=self.encoder, vad=NoSpeech(), now=120)

    def test_expired_profiles_are_purged(self):
        profile = self.enroll()
        store = InMemoryProfiles()
        store.add(profile)
        store.purge(now=1000)
        with self.assertRaises(ValueError): store.get(profile.profile_id, subject_id="person", now=130)


class ReplayTests(unittest.TestCase):
    def test_scope_expiry_and_modified_audio(self):
        current = [0]
        guard = ReplayGuard(ttl_seconds=10, max_entries=2, clock=lambda: current[0])
        audio = np.full(100, 0.1)
        self.assertEqual(guard.check(audio, 16000, subject_id="a").status, "no_exact_reuse_observed")
        self.assertEqual(guard.check(audio, 16000, subject_id="a").status, "exact_audio_reuse")
        self.assertEqual(guard.check(audio, 16000, subject_id="b").status, "no_exact_reuse_observed")
        current[0] = 10
        self.assertEqual(guard.check(audio, 16000, subject_id="a").status, "no_exact_reuse_observed")
        self.assertEqual(guard.check(audio * 0.9, 16000, subject_id="a").status, "no_exact_reuse_observed")
        self.assertLessEqual(len(guard._entries), 2)

    def test_missing_subject_rejected(self):
        with self.assertRaises(ValueError): ReplayGuard().check(np.zeros(100), 16000, subject_id="")


if __name__ == "__main__":
    unittest.main()
