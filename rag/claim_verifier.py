
from rag.evidence_selector import evidence_selector
from rag.nli_verifier import NLIVerifier


class ClaimVerifier:

    def __init__(self, threshold=0.80):

        self.selector = evidence_selector
        self.nli = NLIVerifier()
        self.threshold = threshold

    def verify(self, document, claim):

        candidates = self.selector.select(
            document,
            claim,
            top_k=5
        )

        seen = set()
        evaluations = []

        for candidate in candidates:

            representations = [
                ("original", candidate["text"]),
                ("expanded", candidate["context"])
            ]

            for representation, evidence in representations:

                if not evidence.strip():
                    continue

                normalized = " ".join(evidence.split())

                if normalized in seen:
                    continue

                seen.add(normalized)

                try:

                    result = self.nli.verify(
                        evidence,
                        claim
                    )

                except ValueError:
                    continue

                evaluations.append({
                    "evidence": evidence,
                    "representation": representation,
                    "similarity": candidate["similarity"],
                    "verdict": result["verdict"],
                    "confidence": result["confidence"],
                    "scores": result["scores"]
                })

        supported = [
            item for item in evaluations
            if item["verdict"] == "entailment"
            and item["confidence"] >= self.threshold
        ]

        contradicted = [
            item for item in evaluations
            if item["verdict"] == "contradiction"
            and item["confidence"] >= self.threshold
        ]

        if supported and contradicted:
            status = "conflicting"

        elif contradicted:
            status = "contradicted"

        elif supported:
            status = "supported"

        else:
            status = "uncertain"

        return {
            "claim": claim,
            "status": status,
            "passages_evaluated": len(evaluations),
            "supporting_evidence": supported,
            "contradicting_evidence": contradicted,
            "evaluations": evaluations
        }
