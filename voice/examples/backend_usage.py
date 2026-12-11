"""Integration example: called after the real backend has authenticated a session."""
import asyncio
from dataclasses import dataclass

from voice.pipeline import VoiceProcessor
from voice.schemas import ChallengeSpec
from voice.speech import warmup_speech

# The app startup hook should call warmup_speech() before serving requests.
# It is explicit rather than run at import so tests do not load neural models.
processor = VoiceProcessor()


@dataclass(frozen=True)
class TrustedSession:
    # Construct from backend session storage, never from the mobile request body.
    subject_id: str
    language: str
    challenge: ChallengeSpec | None = None


async def analyze_upload(audio_bytes: bytes, session: TrustedSession):
    if not session.subject_id:
        raise ValueError("An authenticated backend session is required.")
    result = await asyncio.to_thread(
        processor.process, audio_bytes, session.language,
        subject_id=session.subject_id, challenge=session.challenge,
    )
    # The backend decides attempts/authorization and binds command confirmations.
    # Return metadata to the app; never infer account authentication from status='ok'.
    return result.to_dict()
