import json
import os
from threading import Lock
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request

from agent.local_http import model_urlopen
from uuid import uuid4


DEFAULT_MODEL = os.getenv("SAATI_MODEL", "qwen3:4b-instruct")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")


class LLMError(Exception):
    """Inference failed or returned an unusable reply."""


class OllamaClient:
    def __init__(self, model=DEFAULT_MODEL, base_url=OLLAMA_URL, timeout=120):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(self, endpoint, payload=None):
        request = Request(
            self.base_url + endpoint,
            data=json.dumps(payload).encode("utf-8") if payload is not None else None,
            headers={"Content-Type": "application/json"},
        )
        try:
            with model_urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except HTTPError as exc:
            raise LLMError(f"Ollama returned HTTP {exc.code}.") from exc
        except (OSError, ValueError) as exc:
            raise LLMError("Ollama connection failed or returned invalid JSON.") from exc

    def list_models(self):
        return [item["name"] for item in self._request("/api/tags").get("models", [])]

    def is_available(self):
        try:
            return self.model in self.list_models()
        except LLMError:
            return False

    def chat(self, messages, schema=None, temperature=0, think=False):
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": int(os.getenv("SAATI_CONTEXT_SIZE", "8192")),
            },
        }
        if think is not None:
            payload["think"] = think
        if schema is not None:
            payload["format"] = schema

        result = self._request("/api/chat", payload)
        if not isinstance(result, dict) or result.get("error"):
            raise LLMError("Ollama returned an error or invalid reply.")
        if result.get("done") is not True or result.get("done_reason") not in (None, "stop"):
            raise LLMError("Ollama returned an unfinished reply.")
        message = result.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Ollama returned an empty reply.")
        return content

    def generate_text(self, system_prompt, user_message):
        return self.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ])

    def generate_json(self, system_prompt, user_message, schema):
        content = self.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            schema=schema,
        )
        try:
            result = json.loads(content)
        except ValueError as exc:
            raise LLMError("The model returned invalid JSON.") from exc
        if not isinstance(result, dict):
            raise LLMError("Expected a JSON object.")
        return result


class LyzrClient:
    URL = "https://agent-prod.studio.lyzr.ai/v3/inference/chat/"

    def __init__(self, api_key, agent_id, user_id):
        self.api_key = api_key
        self.agent_id = agent_id
        self.user_id = user_id

    @classmethod
    def configured(cls):
        values = [
            os.getenv("LYZR_API_KEY"),
            os.getenv("LYZR_AGENT_ID"),
            os.getenv("LYZR_USER_ID"),
        ]
        return cls(*values) if all(values) else None

    def chat(self, messages, schema=None):
        if os.getenv("SAATI_OFFLINE") == "1":
            raise LLMError("Offline mode is enabled.")

        try:
            import requests
        except ImportError as exc:
            raise LLMError("Install requests to use Lyzr.") from exc

        envelope = {"messages": messages}
        if schema is not None:
            envelope["response_schema"] = schema
            envelope["format_instruction"] = (
                "Return exactly one JSON object matching the schema."
            )

        try:
            response = requests.post(
                self.URL,
                headers={"x-api-key": self.api_key},
                json={
                    "user_id": self.user_id,
                    "agent_id": self.agent_id,
                    "session_id": f"{self.agent_id}-{uuid4().hex}",
                    "message": json.dumps(envelope, ensure_ascii=False),
                },
                timeout=(5, 30),
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise LLMError(f"Lyzr connection failed: {type(exc).__name__}") from exc

        if response.status_code != 200:
            raise LLMError(f"Lyzr returned HTTP {response.status_code}.")
        try:
            body = response.json()
        except ValueError as exc:
            raise LLMError("Lyzr returned an invalid response.") from exc

        content = body.get("response") if isinstance(body, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Lyzr returned an empty reply.")

        content = content.strip()
        if schema is not None:
            try:
                from jsonschema import Draft202012Validator
            except ImportError as exc:
                raise LLMError("Install jsonschema to validate structured replies.") from exc

            lines = content.splitlines()
            if len(lines) >= 3 and lines[0] in ("```json", "```") and lines[-1] == "```":
                content = "\n".join(lines[1:-1])

            try:
                result = json.loads(content)
            except ValueError as exc:
                raise LLMError("Lyzr returned invalid JSON.") from exc
            if not isinstance(result, dict) or not Draft202012Validator(schema).is_valid(result):
                raise LLMError("Lyzr's reply does not match the requested schema.")

        return content


class SaatiClient(OllamaClient):
    def __init__(self):
        super().__init__()
        self._lyzr_retry_at = 0.0
        self._lyzr_lock = Lock()

    def chat(self, messages, schema=None, temperature=0, think=False):
        if os.getenv("SAATI_OFFLINE") != "1" and monotonic() >= self._lyzr_retry_at:
            if self._lyzr_lock.acquire(blocking=False):
                try:
                    online = LyzrClient.configured()
                    if online is not None and monotonic() >= self._lyzr_retry_at:
                        try:
                            return online.chat(messages, schema=schema)
                        except LLMError:
                            self._lyzr_retry_at = monotonic() + 60
                finally:
                    self._lyzr_lock.release()

        return super().chat(messages, schema=schema, temperature=temperature, think=think)


llm = SaatiClient()