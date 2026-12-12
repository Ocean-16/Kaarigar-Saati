"""Voice routes interpret input only. App confirmation precedes any marketplace action."""
from io import BytesIO
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from voice import detect_command
from voice.pipeline import VoiceProcessor
from voice.service import VoiceBusyError, VoiceService, VoiceTimeoutError
from voice.resources import get_language_pack, language_codes
from voice.speech import UnclearSpeechError, VoiceSetupError

router = APIRouter(prefix="/voice")


class Transcript(BaseModel):
    language: str
    text: str = Field(min_length=1, max_length=1500)


def pack(language):
    try:
        return get_language_pack(language)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/languages")
def languages():
    return [{"code": code, "name": pack(code)["name"], "review": pack(code)["review_status"]}
            for code in language_codes()]


@router.post("/interpret")
def interpret(data: Transcript):
    pack(data.language)
    return detect_command(data.text, data.language)


def decode_mobile_audio(audio):
    if audio[:4] in (b"RIFF", b"fLaC"):
        return audio
    # Browser MediaRecorder uses WebM/Opus, Ogg/Opus or MP4/AAC.
    import imageio_ffmpeg

    if audio.startswith(b"\x1a\x45\xdf\xa3"):
        container, suffix, flags = "matroska", ".webm", []
    elif audio.startswith(b"OggS"):
        container, suffix, flags = "ogg", ".ogg", []
    elif audio[4:8] == b"ftyp":
        container, suffix, flags = "mov", ".m4a", ["-enable_drefs", "0"]
    else:
        raise ValueError("Use an audio recording in WAV, FLAC, WebM, Ogg, or MP4 format.")
    try:
        # The MP4 index can be at the end of a phone recording, requiring seeks.
        with TemporaryDirectory() as folder:
            clip = Path(folder) / ("clip" + suffix)
            clip.write_bytes(audio)
            pcm = subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error",
                 "-protocol_whitelist", "file,pipe", "-f", container, *flags, "-i", str(clip),
                 "-map", "0:a:0", "-t", "31", "-ac", "1", "-ar", "16000",
                 "-f", "s16le", "pipe:1"],
                capture_output=True, timeout=12,
            )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Audio decoding timed out") from error
    if pcm.returncode or not pcm.stdout:
        raise ValueError("Cannot decode this recording")
    # A finite WAV header is required by the pipeline's duration check.
    output = BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.stdout)
    return output.getvalue()


class MobileVoiceProcessor(VoiceProcessor):
    def process(self, audio, language, **options):
        return super().process(decode_mobile_audio(audio), language, **options)


def create_voice_service():
    return VoiceService(processor=MobileVoiceProcessor())


async def run_voice(operation, *args, **options):
    try:
        return await operation(*args, **options)
    except VoiceBusyError as error:
        raise HTTPException(503, str(error), headers={"Retry-After": "1"}) from error
    except VoiceTimeoutError as error:
        raise HTTPException(504, str(error)) from error
    except (VoiceSetupError, ImportError, OSError) as error:
        raise HTTPException(503, "Voice models or dependencies unavailable. Use text or buttons.") from error
    except (UnclearSpeechError, ValueError) as error:
        raise HTTPException(422, str(error)) from error


@router.post("/transcribe")
async def transcription(request: Request, language: str, mixed_language: bool = False):
    language = pack(language)["code"]
    if mixed_language and language not in {"en", "hi"}:
        raise HTTPException(422, "Mixed speech currently supports English and Hindi.")
    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > 4 * 1024 * 1024:
            raise HTTPException(413, "Recording exceeds 4 MB")
        audio.extend(chunk)
    result = await run_voice(request.app.state.voice_service.process, bytes(audio), language,
                             mixed_language=mixed_language, assessment_level="verification")
    if result.status == "error":
        issue = result.errors[0] if result.errors else None
        if issue and issue.code == "model_setup_required":
            raise HTTPException(503, "Voice models or dependencies unavailable. Use text or buttons.")
        raise HTTPException(503, "Voice processing could not finish. Please try again.")
    if result.status == "retry" or not result.transcript:
        raise HTTPException(422, result.retry_prompt or "No clear speech. Please record again.")
    return {
        "original": result.transcript,
        "normalized": result.normalized_text or result.transcript,
        "command_language": (result.command or {}).get("language", language),
        "status": result.status,
        "review_prompt": result.retry_prompt,
        "quality": result.to_dict()["quality"],
        "warnings": result.warnings,
    }


@router.post("/speak")
async def synthesis(data: Transcript, request: Request):
    language = pack(data.language)["code"]
    provider = "mms" if os.getenv("KAARIGAR_TTS_PROVIDER") == "mms" and language in {"en", "hi", "as"} else None
    audio = await run_voice(request.app.state.voice_service.speak, data.text, language,
                            timeout_seconds=60, provider=provider)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
