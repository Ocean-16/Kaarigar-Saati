"""Integration example: backend session and consent are validated before upload handling."""
from dataclasses import dataclass

from voice.service import VoiceService
from voice.schemas import ChallengeSpec
from voice.authenticity.speaker import SpeakerProfile

service = VoiceService(max_pending=3)
# Startup hook: service.startup() loads/primes models before serving requests.
# Optional startup cache: voice.speech.warmup_responses().
# Shutdown hook: service.close() (use a worker thread in an async framework).


@dataclass(frozen=True)
class TrustedSession:
    # Build from trusted backend storage, never directly from the mobile body.
    subject_id: str
    language: str
    challenge: ChallengeSpec | None = None
    voice_research_consent: bool = False
    profile: SpeakerProfile | None = None


async def analyze_upload(audio_bytes: bytes, session: TrustedSession):
    if not session.subject_id:
        raise ValueError("An authenticated backend session is required.")
    result = await service.process(
        audio_bytes, session.language, subject_id=session.subject_id,
        challenge=session.challenge,
        speaker_profile=session.profile if session.voice_research_consent else None,
        assess_authenticity=session.voice_research_consent,
        assessment_level="verification", timeout_seconds=30,
    )
    # Backend binds confirmations, counts attempts and makes authorization decisions.
    # VoiceBusyError: return 429 + Retry-After. VoiceTimeoutError: return retry guidance.
    # Never treat status='ok' or a challenge match as secure account authentication.
    return result.to_dict()
