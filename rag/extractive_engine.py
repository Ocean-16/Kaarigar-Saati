
from rag.active_retriever import ActiveRetriever
from rag.source_registry import registry
from datetime import datetime, timezone


class ExtractiveEngine:

    def __init__(self):

        self.retriever = ActiveRetriever(top_k=3)

    def answer(self, question):

        retrieval = self.retriever.retrieve(question)

        evidence = []

        for match in retrieval["matches"]:

            metadata = match["metadata"]

            source = registry.get_source(
                metadata["source"]
            )

            retrieved = datetime.fromisoformat(
                match["retrieved_at"]
            )

            age_hours = (
                datetime.now(timezone.utc) - retrieved
            ).total_seconds() / 3600

            fresh = (
                source is not None
                and 0 <= age_hours < source.refresh_hours
            )

            evidence.append({
                "text": match["text"],
                "title": metadata["title"],
                "url": metadata["url"],
                "similarity": match["similarity"],
                "retrieved_at": match["retrieved_at"],
                "within_refresh_interval": fresh,
                "content_hash": metadata["content_hash"],
                "chunk_index": metadata["chunk_index"]
            })

        return {
            "status": (
                "evidence_available"
                if evidence
                else "insufficient_evidence"
            ),
            "mode": "extractive",
            "evidence": evidence,
            "personal_eligibility_confirmed": False
        }


extractive_engine = ExtractiveEngine()
