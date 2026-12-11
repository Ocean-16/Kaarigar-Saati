
"""Hybrid semantic and lexical evidence ranking."""

import math
import unicodedata

from collections import Counter


class HybridRanker:

    def __init__(
        self,
        k1=1.5,
        b=0.75,
        rrf_k=60,
        min_similarity=0.45
    ):

        self.k1 = k1
        self.b = b
        self.rrf_k = rrf_k
        self.min_similarity = min_similarity

    @staticmethod
    def tokenize(text):

        text = unicodedata.normalize(
            "NFKC",
            text
        ).casefold()

        tokens = []
        current = []

        for character in text:

            category = unicodedata.category(
                character
            )

            if category[0] in ("L", "M", "N"):

                current.append(character)

            elif current:

                tokens.append("".join(current))
                current = []

        if current:

            tokens.append("".join(current))

        return tokens

    def lexical_scores(self, query, documents):

        if not documents:

            return []

        query_terms = sorted(
            set(self.tokenize(query))
        )

        # Avoid candidates qualifying on conversational filler alone. Preserve
        # negation, condition words, amounts and non-English terms.
        filler = {"a", "an", "the", "i", "me", "my", "you", "your", "we", "our",
                  "is", "are", "am", "be", "of", "to", "in", "on", "and", "or",
                  "do", "does", "did", "can", "could", "what", "which", "how", "please"}
        meaningful = [term for term in query_terms if term not in filler]
        if meaningful:
            query_terms = meaningful
        tokenized = [
            self.tokenize(document)
            for document in documents
        ]

        frequencies = [
            Counter(tokens)
            for tokens in tokenized
        ]

        total_documents = len(documents)

        average_length = (
            sum(map(len, tokenized))
            / total_documents
        )

        if average_length == 0:

            return [0.0] * total_documents

        document_frequency = {
            term: sum(
                term in frequency
                for frequency in frequencies
            )
            for term in query_terms
        }

        scores = []

        for tokens, frequency in zip(
            tokenized,
            frequencies
        ):

            score = 0.0

            for term in query_terms:

                tf = frequency[term]

                if tf == 0:

                    continue

                df = document_frequency[term]

                idf = math.log(
                    1 + (
                        total_documents - df + 0.5
                    ) / (df + 0.5)
                )

                numerator = tf * (
                    self.k1 + 1
                )

                denominator = tf + self.k1 * (
                    1 - self.b
                    + self.b * len(tokens)
                    / average_length
                )

                score += (
                    idf * numerator / denominator
                )

            scores.append(score)

        return scores

    def rank(self, query, candidates, top_k=5):

        if not query.strip() or not candidates:

            return []

        if top_k <= 0:

            return []

        lexical = self.lexical_scores(
            query,
            [
                item["text"]
                for item in candidates
            ]
        )

        def tie_breaker(index):
            item = candidates[index]
            authority = {"reviewed": 3, "policy": 3, "program_documentation": 2, "announcement": 1}
            return (item.get("fresh", False), authority.get(item.get("authority"), 0))

        semantic_order = sorted(
            [
                index
                for index, item
                in enumerate(candidates)
                if math.isfinite(item["similarity"])
                and item["similarity"]
                >= self.min_similarity
            ],
            key=lambda index: (candidates[index]["similarity"], *tie_breaker(index)),
            reverse=True
        )

        lexical_order = sorted(
            [
                index
                for index, score
                in enumerate(lexical)
                if score > 0
            ],
            key=lambda index: (lexical[index], *tie_breaker(index)),
            reverse=True
        )

        semantic_ranks = {
            index: rank
            for rank, index in enumerate(
                semantic_order, 1
            )
        }

        lexical_ranks = {
            index: rank
            for rank, index in enumerate(
                lexical_order, 1
            )
        }

        results = []

        for index, item in enumerate(candidates):

            semantic_rank = semantic_ranks.get(index)
            lexical_rank = lexical_ranks.get(index)

            if (
                semantic_rank is None
                and lexical_rank is None
            ):

                continue

            score = 0.0

            if semantic_rank is not None:

                score += 1 / (
                    self.rrf_k + semantic_rank
                )

            if lexical_rank is not None:

                score += 1 / (
                    self.rrf_k + lexical_rank
                )

            results.append({
                **item,
                "lexical_score": lexical[index],
                "semantic_rank": semantic_rank,
                "lexical_rank": lexical_rank,
                "hybrid_score": score
            })

        results.sort(
            key=lambda item: item["hybrid_score"],
            reverse=True
        )

        return results[:top_k]


hybrid_ranker = HybridRanker()
