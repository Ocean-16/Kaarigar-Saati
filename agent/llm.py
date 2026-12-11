
import json
import os

from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


# Default configuration

DEFAULT_MODEL = os.getenv(
    "SAATI_MODEL", "qwen3:4b-instruct"
)

OLLAMA_URL = "http://localhost:11434"


# Custom exception

class LLMError(Exception):
    pass


# General-purpose Ollama client

class OllamaClient:

    def __init__(
        self,
        model=DEFAULT_MODEL,
        base_url=OLLAMA_URL,
        timeout=120
    ):

        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # Communicate with Ollama

    def _request(self, endpoint, payload=None):

        data = None

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")

        request = Request(
            self.base_url + endpoint,
            data=data,
            headers={
                "Content-Type": "application/json"
            },
            method="POST" if data is not None else "GET"
        )

        try:

            with urlopen(
                request,
                timeout=self.timeout
            ) as response:

                return json.loads(response.read())

        except HTTPError as error:

            raise LLMError(
                f"Ollama HTTP error: {error.code}"
            ) from error

        except URLError as error:

            raise LLMError(
                "Unable to connect to Ollama."
            ) from error

        except TimeoutError as error:

            raise LLMError(
                "Ollama response timed out."
            ) from error

        except json.JSONDecodeError as error:

            raise LLMError(
                "Invalid response from Ollama."
            ) from error

    # Check available models

    def list_models(self):

        result = self._request("/api/tags")

        return [
            model["name"]
            for model in result.get("models", [])
        ]

    # Check model availability

    def is_available(self):

        try:
            return self.model in self.list_models()

        except LLMError:
            return False

    # Generate a model response

    def chat(
        self,
        messages,
        schema=None,
        temperature=0,
        think=False
    ):

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": int(
                    os.getenv("SAATI_CONTEXT_SIZE", "8192")
                )
            }
        }

        if think is not None:
            payload["think"] = think

        if schema is not None:
            payload["format"] = schema

        result = self._request(
            "/api/chat",
            payload
        )

        if result.get("error"):
            raise LLMError(result["error"])

        content = result.get(
            "message", {}
        ).get("content")

        if not isinstance(content, str):
            raise LLMError("Invalid model output.")

        if not content.strip():
            raise LLMError("Empty model response.")

        return content

    # Generate an ordinary text response

    def generate_text(
        self,
        system_prompt,
        user_message
    ):

        messages = [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": user_message
            }
        ]

        return self.chat(messages)

    # Generate structured JSON

    def generate_json(
        self,
        system_prompt,
        user_message,
        schema
    ):

        messages = [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": user_message
            }
        ]

        response = self.chat(
            messages,
            schema=schema
        )

        try:

            result = json.loads(response)

        except json.JSONDecodeError as error:

            raise LLMError(
                "Model returned invalid JSON."
            ) from error

        if not isinstance(result, dict):
            raise LLMError(
                "Expected a JSON object."
            )

        return result


# Default client used by Saati

llm = OllamaClient()
