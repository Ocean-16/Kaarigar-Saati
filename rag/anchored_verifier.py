
from rag.nli_verifier import NLIVerifier


class AnchoredVerifier:

    def __init__(self, threshold=0.80):

        self.nli = NLIVerifier()
        self.threshold = threshold

    def evaluate(self, evidence, claim):

        try:
            return self.nli.verify(evidence, claim)

        except ValueError:
            return None

    def verify(self, item):

        claim = item["claim"]

        if not item.get("anchor_valid"):

            return {
                "claim": claim,
                "status": "invalid_anchor"
            }

        quote_result = self.evaluate(
            item["verified_quote"],
            claim
        )

        context_result = self.evaluate(
            item["source_context"],
            claim
        )

        if quote_result is None:

            status = "uncertain"

        elif (
            quote_result["verdict"] == "contradiction"
            and quote_result["confidence"] >= self.threshold
        ):

            status = "contradicted"

        elif (
            context_result is not None
            and context_result["verdict"] == "contradiction"
            and context_result["confidence"] >= self.threshold
        ):

            status = "conflicting"

        elif (
            quote_result["verdict"] == "entailment"
            and quote_result["confidence"] >= self.threshold
        ):

            status = "supported"

        else:

            status = "uncertain"

        return {
            "claim": claim,
            "status": status,
            "quote_verification": quote_result,
            "context_verification": context_result,
            "source": item["source_metadata"],
            "retrieved_at": item["retrieved_at"]
        }

    def verify_all(self, claims):

        return [
            self.verify(item)
            for item in claims
        ]
