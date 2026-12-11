
from rag.claim_extractor import claim_extractor
from rag.claim_verifier import ClaimVerifier


class AnswerVerifier:

    def __init__(self):

        self.extractor = claim_extractor
        self.verifier = ClaimVerifier()

    def verify(self, question, answer, documents):

        claims = self.extractor.extract(
            question,
            answer
        )

        results = []

        for claim in claims:

            supporting = []
            contradicting = []

            for document in documents:

                result = self.verifier.verify(
                    document,
                    claim
                )

                for item in result["supporting_evidence"]:

                    supporting.append({
                        "source_id": document["source_id"],
                        "url": document["url"],
                        **item
                    })

                for item in result["contradicting_evidence"]:

                    contradicting.append({
                        "source_id": document["source_id"],
                        "url": document["url"],
                        **item
                    })

            if supporting and contradicting:
                status = "conflicting"

            elif contradicting:
                status = "contradicted"

            elif supporting:
                status = "supported"

            else:
                status = "uncertain"

            results.append({
                "claim": claim,
                "status": status,
                "supporting_evidence": supporting,
                "contradicting_evidence": contradicting
            })

        supported_claims = [
            item for item in results
            if item["status"] == "supported"
        ]

        rejected_claims = [
            item for item in results
            if item["status"] != "supported"
        ]

        total = len(results)

        verification_rate = (
            len(supported_claims) / total
            if total else 0.0
        )

        passed = (
            total > 0
            and not rejected_claims
        )

        return {
            "passed": passed,
            "total_claims": total,
            "supported_count": len(supported_claims),
            "rejected_count": len(rejected_claims),
            "verification_rate": verification_rate,
            "supported_claims": supported_claims,
            "rejected_claims": rejected_claims,
            "results": results
        }
