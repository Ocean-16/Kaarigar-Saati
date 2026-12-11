
from rag.structured_draft import structured_draft
from rag.anchored_verifier import AnchoredVerifier


class VerifiedEngine:

    def __init__(self):

        self.generator = structured_draft
        self.verifier = AnchoredVerifier()

    def answer(self, question):

        claims = self.generator.generate(question)

        verified = []
        rejected = []
        seen = set()

        for item in claims:

            result = self.verifier.verify(item)

            if result["status"] != "supported":

                rejected.append(result)
                continue

            if result.get("context_verification") is None:

                rejected.append({
                    "claim": item["claim"],
                    "status": "context_unavailable"
                })

                continue

            quote = item["verified_quote"]

            normalized = " ".join(quote.split())

            if normalized in seen:
                continue

            seen.add(normalized)

            verified.append({
                "claim": item["claim"],
                "evidence": quote,
                "source": item["source_metadata"]["title"],
                "url": item["source_metadata"]["url"],
                "retrieved_at": item["retrieved_at"]
            })

        return {
            "status": (
                "evidence_available"
                if verified
                else "insufficient_evidence"
            ),
            "verified_evidence": verified,
            "rejected_claims": rejected,
            "total_claims": len(claims),
            "supported_count": len(verified),
            "retrieval_mode": "local",
            "personal_eligibility_confirmed": False
        }


verified_engine = VerifiedEngine()
