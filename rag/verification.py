
from pathlib import Path

from rag.cache import KnowledgeCache, cache


APPROVED_PATH = (
    Path(__file__).parent / "approved_knowledge"
)


class KnowledgeVerifier:

    def __init__(self, raw_cache=None, approved_cache=None):

        self.raw_cache = (
            raw_cache if raw_cache is not None
            else cache
        )

        self.approved_cache = (
            approved_cache if approved_cache is not None
            else KnowledgeCache(APPROVED_PATH)
        )

    def review(self, source_id):

        document = self.raw_cache.load(source_id)

        if document is None:
            raise ValueError("Document unavailable")

        self.raw_cache.validate(document)

        return {
            "source_id": source_id,
            "title": document["title"],
            "url": document["url"],
            "word_count": len(document["text"].split()),
            "content_hash": document["content_hash"],
            "retrieved_at": document["retrieved_at"],
            "text": document["text"]
        }

    def approve(self, source_id, reviewed_hash):

        document = self.raw_cache.load(source_id)

        if document is None:
            raise ValueError("Document unavailable")

        if document["content_hash"] != reviewed_hash:
            raise ValueError(
                "Document changed after review"
            )

        return self.approved_cache.save(document)

    def get_approved(self, source_id):

        return self.approved_cache.load(source_id)


verifier = KnowledgeVerifier()
