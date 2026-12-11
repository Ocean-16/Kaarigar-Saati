"""Real loopback HTTP checks with a test-double processor, not model accuracy."""
import base64
import json
import threading
import unittest
import urllib.error
import urllib.request

from voice.demo import DemoServer
from voice.schemas import VoiceResult, LanguageInfo


class FakeProcessor:
    def process(self, *args, **kwargs):
        return VoiceResult("ok", LanguageInfo("en"), transcript="test double")


class DemoHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = DemoServer(("127.0.0.1", 0), processor=FakeProcessor())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, path, body=None, headers=None):
        request = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
                                         headers={"Content-Type": "application/json", **(headers or {})})
        return urllib.request.urlopen(request, timeout=5)

    def test_page_and_health(self):
        with self.request("/") as r:
            self.assertIn(b"Voice test bench", r.read())
            self.assertEqual(r.headers["Cache-Control"], "no-store")
        with self.request("/health") as r: self.assertEqual(json.load(r)["status"], "ready")

    def test_mutation_requires_token(self):
        with self.assertRaises(urllib.error.HTTPError) as error: self.request("/challenge", {})
        self.assertEqual(error.exception.code, 403)

    def test_foreign_origin_rejected_even_with_token(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("/challenge", {}, {"X-Voice-Demo-Token": self.server.token, "Origin": "https://foreign.example"})
        self.assertEqual(error.exception.code, 403)

    def test_foreign_host_rejected(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("/challenge", {}, {"X-Voice-Demo-Token": self.server.token, "Host": "foreign.example"})
        self.assertEqual(error.exception.code, 403)

    def test_challenge_attempts_are_bounded(self):
        headers = {"X-Voice-Demo-Token": self.server.token}
        with self.request("/challenge", {}, headers) as r: self.assertEqual(len(json.load(r)["digits"]), 4)
        body = {"audio": base64.b64encode(b"test-double-audio").decode(), "check_challenge": True}
        for _ in range(3):
            with self.request("/process", body, headers) as r: self.assertEqual(json.load(r)["account_authorization"], "not_performed")
        with self.assertRaises(urllib.error.HTTPError) as error: self.request("/process", body, headers)
        self.assertEqual(error.exception.code, 400)

    def test_enrollment_requires_explicit_boolean_consent(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("/enroll", {"consent": "yes"}, {"X-Voice-Demo-Token": self.server.token})
        self.assertEqual(error.exception.code, 400)

    def test_revocation_is_available_while_inference_busy(self):
        self.server.worker.acquire()
        try:
            with self.request("/revoke", {}, {"X-Voice-Demo-Token": self.server.token}) as r:
                self.assertEqual(json.load(r)["status"], "temporary_profiles_removed")
        finally: self.server.worker.release()


if __name__ == "__main__": unittest.main()
