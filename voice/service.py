"""Bounded async backend adapter. CPU models stay off the API's event loop."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import math
import threading
import time

from .audio import MAX_AUDIO_BYTES
from .pipeline import VoiceProcessor
from .speech import speak, warmup_speech


class VoiceBusyError(RuntimeError):
    retry_after_seconds = 1


class VoiceTimeoutError(TimeoutError):
    pass


class VoiceService:
    """One CPU worker, bounded total in-flight/queued jobs, explicit backpressure.

    A response deadline cancels queued work. Python cannot forcibly interrupt a
    running neural kernel; its slot stays reserved until completion, and the
    timed-out result is discarded. Never retry an authorized action implicitly.
    """

    def __init__(self, *, processor=None, max_pending=3):
        if isinstance(max_pending, bool) or not isinstance(max_pending, int) or not 1 <= max_pending <= 16:
            raise ValueError("Use 1–16 pending voice requests.")
        self.processor = processor or VoiceProcessor()
        self._slots = threading.BoundedSemaphore(max_pending)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kaarigar-voice")
        self._closed = False
        self._state_lock = threading.Lock()

    def startup(self, *, languages=("en", "hi", "as"), include_tts=True):
        # Call synchronously in startup, before accepting concurrent requests.
        return warmup_speech(languages, include_tts=include_tts, prime=True)

    async def _submit(self, function, *, timeout_seconds):
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("Use a positive finite response timeout.")
        deadline = time.monotonic() + timeout_seconds
        def job():
            if time.monotonic() >= deadline:
                raise VoiceTimeoutError("Voice request expired in the queue. Please retry.")
            return function()
        with self._state_lock:
            if self._closed:
                raise RuntimeError("Voice service is closed.")
            if not self._slots.acquire(blocking=False):
                raise VoiceBusyError("Voice processing is busy. Please retry shortly.")
            try:
                future = self._pool.submit(job)
            except Exception:
                self._slots.release()
                raise
        future.add_done_callback(lambda _: self._slots.release())
        try:
            return await asyncio.wait_for(asyncio.wrap_future(future), timeout_seconds)
        except asyncio.TimeoutError as error:
            raise VoiceTimeoutError("Voice processing took too long. Please retry.") from error

    async def process(self, audio, language, *, timeout_seconds=30, **options):
        if not isinstance(audio, (bytes, bytearray)) or not 0 < len(audio) <= MAX_AUDIO_BYTES:
            raise ValueError("Provide bounded encoded WAV/FLAC bytes.")
        # Copy mutable bytearrays so concurrent caller changes cannot alter work.
        payload = bytes(audio)
        return await self._submit(lambda: self.processor.process(payload, language, **options),
                                  timeout_seconds=timeout_seconds)

    async def speak(self, text, language, *, timeout_seconds=30, quality="balanced", provider=None):
        options = {"quality": quality}
        if provider is not None:
            options["provider"] = provider
        return await self._submit(lambda: speak(text, language, **options), timeout_seconds=timeout_seconds)

    def close(self):
        with self._state_lock:
            self._closed = True
        self._pool.shutdown(wait=True, cancel_futures=True)
