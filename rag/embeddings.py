
import json
import math
import os
import urllib.request
from agent.local_http import model_urlopen


OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434"
)

EMBEDDING_MODEL = "bge-m3"


class EmbeddingEngine:

    def __init__(self):
        self.model = EMBEDDING_MODEL
        self.url = f"{OLLAMA_URL}/api/embed"

    def embed_batch(self, texts):

        if not texts:
            raise ValueError("No input text provided")

        payload = {
            "model": self.model,
            "input": texts,
            "truncate": False
        }

        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json"
            },
            method="POST"
        )

        with model_urlopen(
            request, timeout=120
        ) as response:

            result = json.loads(response.read())

        vectors = result["embeddings"]

        if len(vectors) != len(texts):
            raise ValueError("Embedding count mismatch")

        return vectors

    def embed(self, text):

        return self.embed_batch([text])[0]

    @staticmethod
    def similarity(vector_a, vector_b):

        if len(vector_a) != len(vector_b):
            raise ValueError("Vector dimension mismatch")

        dot_product = sum(
            a * b
            for a, b in zip(vector_a, vector_b)
        )

        norm_a = math.sqrt(
            sum(a * a for a in vector_a)
        )

        norm_b = math.sqrt(
            sum(b * b for b in vector_b)
        )

        if norm_a == 0 or norm_b == 0:
            raise ValueError("Zero-length vector")

        return dot_product / (norm_a * norm_b)


embedding_engine = EmbeddingEngine()
