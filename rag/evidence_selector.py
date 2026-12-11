
from rag.embeddings import embedding_engine


class EvidenceSelector:

    def __init__(self):

        self.embedding_engine = embedding_engine
        self.cache = {}

    def build_passages(self, lines):

        passages = []
        seen = set()

        for size in (1, 2, 4, 16):

            for start in range(len(lines)):

                end = start + size

                if end > len(lines):
                    continue

                passage = "\n".join(lines[start:end])

                if not 5 <= len(passage.split()) <= 100:
                    continue

                if passage in seen:
                    continue

                seen.add(passage)

                passages.append({
                    "text": passage,
                    "start": start,
                    "end": end
                })

        return passages

    @staticmethod
    def is_short_line(line):

        return (
            1 <= len(line.split()) <= 12
            and not line.endswith((".", "!", "?"))
        )

    def expand_context(self, lines, start, end):

        left = start
        right = end

        while left > 0:

            if not self.is_short_line(lines[left - 1]):
                break

            candidate = "\n".join(lines[left - 1:right])

            if len(candidate.split()) > 120:
                break

            left -= 1

        while right < len(lines):

            if not self.is_short_line(lines[right]):
                break

            candidate = "\n".join(lines[left:right + 1])

            if len(candidate.split()) > 120:
                break

            right += 1

        return "\n".join(lines[left:right])

    def prepare_document(self, document):

        source_id = document["source_id"]
        content_hash = document["content_hash"]

        existing = self.cache.get(source_id)

        if (
            existing is not None
            and existing["content_hash"] == content_hash
        ):
            return existing

        lines = [
            line.strip()
            for line in document["text"].splitlines()
            if line.strip()
        ]

        passages = self.build_passages(lines)

        vectors = []

        for start in range(0, len(passages), 32):

            batch = passages[start:start + 32]

            vectors.extend(
                self.embedding_engine.embed_batch([
                    item["text"] for item in batch
                ])
            )

        prepared = {
            "content_hash": content_hash,
            "lines": lines,
            "passages": passages,
            "vectors": vectors
        }

        self.cache[source_id] = prepared

        return prepared

    def select(self, document, claim, top_k=3):

        prepared = self.prepare_document(document)

        claim_vector = self.embedding_engine.embed(claim)

        results = []

        for passage, vector in zip(
            prepared["passages"],
            prepared["vectors"]
        ):

            similarity = self.embedding_engine.similarity(
                claim_vector,
                vector
            )

            results.append({
                "text": passage["text"],
                "similarity": similarity,
                "start": passage["start"],
                "end": passage["end"]
            })

        results.sort(
            key=lambda item: item["similarity"],
            reverse=True
        )

        selected = results[:top_k]

        for result in selected:

            result["context"] = self.expand_context(
                prepared["lines"],
                result["start"],
                result["end"]
            )

        return selected


evidence_selector = EvidenceSelector()
