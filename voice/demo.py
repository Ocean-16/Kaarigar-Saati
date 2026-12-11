"""Loopback-only voice test bench. It is not a production authentication service."""
import argparse
import base64
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
import time
import uuid

from .authenticity.speaker import ConsentRecord, InMemoryProfiles, enroll_speaker
from .pipeline import VoiceProcessor
from .schemas import Assessment, ChallengeSpec
from .speech import speak

MAX_BODY = 32 * 1024 * 1024


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, *, processor=None, smoke_file=None):
        self.processor = processor or VoiceProcessor()
        self.token = secrets.token_hex(32)
        self.subject_id = "local-demo-" + uuid.uuid4().hex
        self.profiles = InMemoryProfiles()
        self.profile_id = None
        self.challenge = None
        self.attempts = 0
        self.worker = threading.Lock()
        self.smoke_file = Path(smoke_file) if smoke_file else None
        super().__init__(address, DemoHandler)

    def server_close(self):
        self.profiles.revoke(subject_id=self.subject_id)
        super().server_close()

    def service_actions(self):
        self.profiles.purge()


class DemoHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Never log recordings, transcripts, consent records or challenge digits.
        pass

    def _send(self, code, payload, content_type="application/json"):
        if content_type == "application/json":
            payload = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def _origin_ok(self):
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def _authorized(self):
        return self._origin_ok() and secrets.compare_digest(self.headers.get("X-Voice-Demo-Token", ""), self.server.token)

    def do_GET(self):
        if not self._origin_ok():
            self._send(403, {"error": "Local-origin requests only."})
            return
        if self.path == "/":
            page = Path(__file__).with_name("demo.html").read_text(encoding="utf-8").replace(
                "__DEMO_TOKEN__", self.server.token
            )
            self._send(200, page.encode(), "text/html; charset=utf-8")
        elif self.path == "/health":
            self._send(200, {"status": "ready", "scope": "local research test bench"})
        elif self.path == "/smoke" and self._authorized():
            file = self.server.smoke_file
            self._send(200, json.loads(file.read_text()) if file and file.exists() else {"scope": "No saved model run supplied."})
        else:
            self._send(404, {"error": "Not found."})

    @staticmethod
    def _audio(value):
        if not isinstance(value, str):
            raise ValueError("Supply encoded WAV/FLAC audio.")
        try:
            return base64.b64decode(value, validate=True)
        except (ValueError, TypeError) as error:
            raise ValueError("Audio encoding is invalid.") from error

    def do_POST(self):
        if not self._authorized():
            self._send(403, {"error": "Local origin and demo token required."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("Request is empty or exceeds the demo size limit.")
            self.connection.settimeout(120)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Send a JSON object.")
        except (ValueError, TimeoutError):
            self._send(400, {"error": "Invalid or oversized request."})
            return
        if self.path == "/revoke":
            self.server.profiles.revoke(subject_id=self.server.subject_id)
            self.server.profile_id = None
            self._send(200, {"status": "temporary_profiles_removed"})
            return
        if not self.server.worker.acquire(blocking=False):
            self._send(429, {"error": "A voice task is running. Wait for its result."})
            return
        try:
            if self.path == "/challenge":
                current = time.time()
                digits = "".join(secrets.choice("0123456789") for _ in range(4))
                self.server.challenge = ChallengeSpec(uuid.uuid4().hex, digits, current, current + 120)
                self.server.attempts = 0
                self._send(200, {"digits": digits, "expires_in_seconds": 120,
                                  "scope": "Three-attempt research demonstration, not account authentication."})
            elif self.path == "/process":
                audio = self._audio(body.get("audio"))
                challenge = None
                if body.get("check_challenge"):
                    challenge = self.server.challenge
                    if challenge is None or self.server.attempts >= 3:
                        raise ValueError("Create a new demo challenge before testing. Three attempts maximum per demo challenge.")
                    self.server.attempts += 1
                profile = None
                if self.server.profile_id:
                    try:
                        profile = self.server.profiles.get(self.server.profile_id, subject_id=self.server.subject_id)
                    except ValueError:
                        self.server.profile_id = None
                result = self.server.processor.process(
                    audio, body.get("language", "en"), mixed_language=bool(body.get("mixed")),
                    cross_check=body.get("cross_check") is True,
                    noise_reference=self._audio(body["noise_reference"]) if body.get("noise_reference") else None,
                    challenge=challenge, subject_id=self.server.subject_id, speaker_profile=profile,
                    assess_authenticity=body.get("research_consent") is True,
                    assessment_level=body.get("assessment_level", "verification"),
                )
                if profile and self.server.profile_id != profile.profile_id:
                    result = replace(result, authenticity=replace(result.authenticity,
                                     speaker=Assessment("unavailable", reason="consent_revoked_during_request")))
                self._send(200, {"result": result.to_dict(), "demo_attempts_used": self.server.attempts,
                                  "profile_available": self.server.profile_id is not None,
                                  "source": body.get("source", "user_supplied"),
                                  "account_authorization": "not_performed"})
            elif self.path == "/enroll":
                if body.get("consent") is not True:
                    raise ValueError("Explicit consent is required for the temporary local profile.")
                current = time.time()
                consent = ConsentRecord(self.server.subject_id, uuid.uuid4().hex, current, current + 1800, "local-demo-v1")
                clips = body.get("recordings")
                if not isinstance(clips, list) or not 3 <= len(clips) <= 5:
                    raise ValueError("Provide 3–5 separate enrollment clips.")
                profile = enroll_speaker([self._audio(clip) for clip in clips],
                                          subject_id=self.server.subject_id, consent=consent,
                                          encoder=self.server.processor.speaker_encoder, vad=self.server.processor.vad)
                self.server.profiles.revoke(subject_id=self.server.subject_id)
                self.server.profiles.add(profile)
                self.server.profile_id = profile.profile_id
                self._send(200, {"status": "enrolled_for_research", "clips": profile.enrollment_clips,
                                  "expires_at": profile.expires_at, "storage": "memory only",
                                  "warning": "Not proof of identity. No calibrated acceptance threshold configured."})
            elif self.path == "/speak":
                data = speak(body.get("text", ""), body.get("language", "en"), quality=body.get("quality", "balanced"))
                self._send(200, data, "audio/wav")
            else:
                self._send(404, {"error": "Not found."})
        except ValueError as error:
            self._send(400, {"error": str(error)})
        except Exception:
            self._send(500, {"error": "This test could not finish. Check local model setup and try again."})
        finally:
            self.server.worker.release()


def main():
    import faulthandler
    import signal
    faulthandler.enable()
    if hasattr(signal, "SIGUSR1"):
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--smoke-file", type=Path)
    parser.add_argument("--no-preload", action="store_true", help="Skip normal startup model preloading")
    parser.add_argument("--precache-prompts", action="store_true", help="Render fixed language-pack prompts once for fast replies")
    args = parser.parse_args()
    if not args.no_preload:
        from .speech import warmup_speech
        print("Loading local speech models before starting request threads…", flush=True)
        print("Ready models: " + ", ".join(warmup_speech(prime=True)), flush=True)
    if args.precache_prompts:
        from .speech import warmup_responses
        print("Preparing fixed spoken prompts for fast playback…", flush=True)
        for language in ("en", "hi", "as"):
            completed = warmup_responses((language,))
            print(f"Cached {len(completed)} fixed {language} prompts", flush=True)
    server = DemoServer(("127.0.0.1", args.port), smoke_file=args.smoke_file)
    if not args.no_preload:
        from .speech import _models_dir
        for language in ("en", "hi"):
            reference = _models_dir() / "references" / f"{language}.wav"
            if reference.is_file():
                server.processor.process(reference, language)
        print("Interactive recognition paths primed.", flush=True)
    print(f"Voice test bench: http://127.0.0.1:{server.server_port}", flush=True)
    print("Local research only. Temporary profiles disappear on exit or revocation.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__": main()
