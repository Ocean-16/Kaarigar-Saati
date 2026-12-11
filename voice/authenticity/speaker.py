"""Explicit consent, in-memory enrollment and experimental speaker evidence."""
from dataclasses import dataclass
import hashlib
import math
import threading
import time
import uuid

import numpy as np

from ..audio import decode_audio, mono_for_processing
from ..schemas import Assessment
from .models import SileroVAD, WeSpeakerEncoder


@dataclass(frozen=True)
class ConsentRecord:
    subject_id: str
    consent_id: str
    granted_at: float
    expires_at: float
    notice_version: str
    purpose: str = "experimental_speaker_verification"

    def validate(self, subject_id, now):
        if not self.subject_id or self.subject_id != subject_id or not self.consent_id or not self.notice_version:
            raise ValueError("Consent must identify this subject, its record and notice version.")
        if self.purpose != "experimental_speaker_verification":
            raise ValueError("Consent does not cover speaker-verification research.")
        if not all(isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v)
                   for v in (self.granted_at, self.expires_at, now)):
            raise ValueError("Consent timestamps must be finite epoch seconds.")
        if not self.granted_at <= now < self.expires_at:
            raise ValueError("Speaker-verification consent is not active.")


@dataclass(frozen=True)
class ThresholdPolicy:
    threshold: float
    calibration_id: str

    def validate(self, low=-float("inf"), high=float("inf")):
        if not self.calibration_id or not isinstance(self.threshold, (int, float)) or isinstance(self.threshold, bool) or not math.isfinite(self.threshold) or not low <= self.threshold <= high:
            raise ValueError("Supply a finite threshold and its evaluation/calibration record ID.")


@dataclass(frozen=True)
class SpeakerProfile:
    profile_id: str
    subject_id: str
    model_id: str
    embedding: tuple[float, ...]  # sensitive; never include in normal processing results
    consent: ConsentRecord
    created_at: float
    expires_at: float
    enrollment_clips: int


def enroll_speaker(recordings, *, subject_id, consent, encoder=None, vad=None, now=None):
    current = time.time() if now is None else now
    if not isinstance(consent, ConsentRecord):
        raise ValueError("Explicit, recorded consent is required before enrollment.")
    consent.validate(subject_id, current)
    if not 3 <= len(recordings) <= 5:
        raise ValueError("Provide 3–5 distinct recordings for enrollment.")
    encoder, vad = encoder or WeSpeakerEncoder(), vad or SileroVAD()
    embeddings, fingerprints = [], set()
    for recording in recordings:
        decoded = decode_audio(recording)
        samples, _ = mono_for_processing(decoded)
        duration = len(samples) / decoded.sample_rate_hz
        if not 3 <= duration <= 20:
            raise ValueError("Enrollment clips must last 3–20 seconds.")
        fingerprint = hashlib.sha256(samples.tobytes()).hexdigest()
        if fingerprint in fingerprints:
            raise ValueError("Record separate enrollment clips instead of reusing one file.")
        fingerprints.add(fingerprint)
        activity = vad.analyze(samples, decoded.sample_rate_hz)
        if activity.speech_duration_seconds is None or activity.speech_duration_seconds < 1.5:
            raise ValueError("Each enrollment clip needs at least 1.5 seconds of detected speech.")
        value = np.asarray(encoder.encode(samples, decoded.sample_rate_hz), dtype="float64")
        if value.shape != (256,) or not np.isfinite(value).all() or np.linalg.norm(value) <= 0:
            raise ValueError("Invalid speaker embedding.")
        embeddings.append(value / np.linalg.norm(value))
    centroid = np.mean(embeddings, axis=0)
    norm = float(np.linalg.norm(centroid))
    if norm < 0.01:
        raise ValueError("Enrollment recordings are inconsistent; record again.")
    return SpeakerProfile(uuid.uuid4().hex, subject_id, encoder.model_id,
                          tuple(float(v) for v in centroid / norm), consent, current,
                          min(consent.expires_at, current + 1800), len(recordings))


def verify_speaker(samples, rate, profile, *, subject_id, encoder=None, policy=None, now=None):
    current = time.time() if now is None else now
    if not isinstance(profile, SpeakerProfile):
        raise ValueError("Provide an enrolled SpeakerProfile.")
    profile.consent.validate(subject_id, current)
    if profile.subject_id != subject_id or current >= profile.expires_at:
        raise ValueError("Speaker profile is expired or belongs to another subject.")
    encoder = encoder or WeSpeakerEncoder()
    if profile.model_id != encoder.model_id:
        raise ValueError("Enrollment and verification must use the same model version.")
    expected = np.asarray(profile.embedding, dtype="float64")
    actual = np.asarray(encoder.encode(samples, rate), dtype="float64")
    if expected.shape != (256,) or actual.shape != (256,) or not np.isfinite(actual).all() or not np.isfinite(expected).all() or min(np.linalg.norm(actual), np.linalg.norm(expected)) <= 0:
        raise ValueError("Invalid verification embedding.")
    score = float(np.clip(expected @ actual / (np.linalg.norm(expected) * np.linalg.norm(actual)), -1, 1))
    if policy is None:
        return Assessment("uncalibrated", encoder.model_id, score, "cosine_similarity",
                          reason="no_evaluated_threshold; not an identity decision")
    policy.validate(-1, 1)
    return Assessment("candidate_match" if score >= policy.threshold else "candidate_mismatch",
                      encoder.model_id, score, "cosine_similarity", policy.threshold,
                      policy.calibration_id, "supplementary_research_evidence")


class InMemoryProfiles:
    """Temporary demo store. Production persistence/encryption belongs to the backend."""

    def __init__(self):
        self._profiles = {}
        self._lock = threading.Lock()

    def add(self, profile):
        with self._lock:
            if len(self._profiles) >= 32 and profile.profile_id not in self._profiles:
                raise ValueError("Temporary profile storage is full; revoke expired profiles first.")
            self._profiles[profile.profile_id] = profile

    def purge(self, *, now=None):
        current = time.time() if now is None else now
        with self._lock:
            for key in list(self._profiles):
                if current >= min(self._profiles[key].expires_at, self._profiles[key].consent.expires_at):
                    del self._profiles[key]

    def get(self, profile_id, *, subject_id, now=None):
        current = time.time() if now is None else now
        with self._lock:
            profile = self._profiles.get(profile_id)
            if profile is None or profile.subject_id != subject_id:
                raise ValueError("Speaker profile not found for this subject.")
            if current >= profile.expires_at:
                del self._profiles[profile_id]
                raise ValueError("Speaker profile has expired.")
            profile.consent.validate(subject_id, current)
            return profile

    def revoke(self, *, subject_id):
        with self._lock:
            for key in list(self._profiles):
                if self._profiles[key].subject_id == subject_id:
                    del self._profiles[key]
