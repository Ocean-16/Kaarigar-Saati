"""Structured results returned by the voice module."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class AudioQuality:
    duration_seconds: float
    sample_rate_hz: int
    channels: int
    rms_dbfs: float | None = None
    peak_dbfs: float | None = None
    clipping_fraction: float | None = None
    speech_duration_seconds: float | None = None
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class SpectralFeatures:
    sample_rate_hz: int
    fft_peak_hz: float | None
    spectral_centroid_hz: float | None
    mean_spectral_flatness: float | None
    stft_frame_count: int
    stft_window_samples: int
    stft_hop_samples: int


@dataclass(frozen=True)
class NoiseReductionInfo:
    applied: bool
    method: str | None
    reason: str
    strength: float | None = None
    reference_duration_seconds: float | None = None


@dataclass(frozen=True)
class LanguageInfo:
    requested: str
    detected: str | None = None
    detection_method: str = "not_available"
    observed_scripts: tuple[str, ...] = ()
    review_status: str = "unreviewed"


@dataclass(frozen=True)
class SpeechActivity:
    status: str
    method: str
    segments: tuple[tuple[float, float], ...] = ()
    speech_duration_seconds: float | None = None
    reason: str | None = None


@dataclass(frozen=True)
class ChallengeSpec:
    """Trusted challenge supplied by the authenticated backend, not the client."""

    challenge_id: str
    digits: str
    issued_at: float
    expires_at: float


@dataclass(frozen=True)
class ChallengeResult:
    challenge_id: str | None
    status: str
    matched: bool | None
    reason: str


@dataclass(frozen=True)
class Assessment:
    """An evidence score is not a probability or an authorization decision."""

    status: str
    method: str | None = None
    score: float | None = None
    score_name: str | None = None
    threshold: float | None = None
    calibration_id: str | None = None
    reason: str | None = None
    experimental: bool = True


@dataclass(frozen=True)
class AuthenticityAssessment:
    speaker: Assessment = field(default_factory=lambda: Assessment("not_requested"))
    synthetic_voice: Assessment = field(default_factory=lambda: Assessment("not_requested"))
    replay: Assessment = field(default_factory=lambda: Assessment("not_requested"))
    multiple_speakers: Assessment = field(default_factory=lambda: Assessment("not_assessed", reason="not_processed"))
    acoustic_replay: Assessment = field(default_factory=lambda: Assessment("not_requested"))
    supplementary_only: bool = True
    overlapping_speech: Assessment = field(default_factory=lambda: Assessment("not_assessed", reason="not_processed"))


@dataclass(frozen=True)
class VoiceIssue:
    code: str
    message: str


@dataclass(frozen=True)
class VoiceResult:
    status: str
    language: LanguageInfo
    schema_version: str = "1.1"
    transcript: str | None = None
    normalized_text: str | None = None
    quality: AudioQuality | None = None
    processed_quality: AudioQuality | None = None
    activity: SpeechActivity | None = None
    spectral_features: SpectralFeatures | None = None
    noise_reduction: NoiseReductionInfo | None = None
    command: dict[str, Any] | None = None
    normalization: dict[str, Any] | None = None
    recognition: dict[str, Any] | None = None
    challenge: ChallengeResult | None = None
    authenticity: AuthenticityAssessment = field(default_factory=AuthenticityAssessment)
    retry_prompt: str | None = None
    warnings: tuple[str, ...] = ()
    errors: tuple[VoiceIssue, ...] = ()
    timings_ms: dict[str, float] = field(default_factory=dict)
    processing: dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        """JSON-safe metadata; never includes raw audio or speaker embeddings."""
        return asdict(self)
