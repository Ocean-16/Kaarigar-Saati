"""Voice routes interpret input only. App confirmation precedes any marketplace action."""
import subprocess
from fastapi import Request
from starlette.concurrency import run_in_threadpool

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from voice import detect_command, normalize_text, speak, transcribe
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


def inference(fn, value, language):
    pack(language)
    try:
        return fn(value, language)
    except (VoiceSetupError, ImportError, OSError) as error:
        raise HTTPException(503, "Voice models or dependencies unavailable. Use text or buttons.") from error
    except (UnclearSpeechError, ValueError) as error:
        raise HTTPException(422, str(error)) from error


def decode_and_transcribe(audio, language):
    if audio[:4] != b"RIFF":
        # Expo records AAC in an MP4 container. Keep all decoded audio in memory.
        import imageio_ffmpeg
        try:
            wav = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error",
                                  "-protocol_whitelist", "pipe", "-f", "mov", "-i", "pipe:0",
                                  "-map", "0:a:0", "-t", "31", "-ac", "1", "-ar", "16000",
                                  "-f", "wav", "pipe:1"], input=audio, capture_output=True, timeout=12)
        except subprocess.TimeoutExpired as error:
            raise ValueError("Audio decoding timed out") from error
        if wav.returncode or not wav.stdout:
            raise ValueError("Cannot decode this recording")
        audio = wav.stdout
    return transcribe(audio, language)


@router.post("/transcribe")
async def transcription(request: Request, language: str):
    pack(language)
    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > 4 * 1024 * 1024:
            raise HTTPException(413, "Recording exceeds 4 MB")
        audio.extend(chunk)
    text = await run_in_threadpool(inference, decode_and_transcribe, bytes(audio), language)
    return {"original": text, "normalized": normalize_text(text, language)}


@router.post("/speak")
def synthesis(data: Transcript):
    audio = inference(speak, data.text, data.language)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
