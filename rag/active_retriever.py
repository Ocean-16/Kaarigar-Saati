
import re

import chromadb

from rag.source_registry import registry
from rag.indexer import indexer
from rag.embeddings import embedding_engine
from rag.chunking import chunker
from rag.store import DB_PATH


class ActiveRetriever:

    def __init__(
        self,
        knowledge_indexer=None,
        top_k=3,
        min_similarity=0.45
    ):

        self.indexer = (
            knowledge_indexer
            if knowledge_indexer is not None
            else indexer
        )

        self.verifier = self.indexer.verifier
        self.top_k = top_k
        self.min_similarity = min_similarity

        self.client = chromadb.PersistentClient(
            path=str(DB_PATH)
        )

    def retrieve(self, query, source_ids=None):

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Empty query")

        collections = {
            getattr(collection, "name", collection)
            for collection in self.client.list_collections()
        }

        active = []
        skipped = []

        for source in registry.list_sources():

            source_id = source.source_id
            if source_ids is not None and source_id not in source_ids:
                continue

            try:
                document = self.verifier.get_approved(
                    source_id
                )

            except (ValueError, OSError, KeyError,
                    TypeError, AttributeError):

                skipped.append({
                    "source": source_id,
                    "reason": "invalid_approved_document"
                })

                continue

            if document is None:
                continue

            name = self.indexer.collection_name(
                document
            )

            if name not in collections:

                skipped.append({
                    "source": source_id,
                    "reason": "not_indexed"
                })

                continue

            collection = self.client.get_collection(
                name=name,
                embedding_function=None
            )

            expected = len(
                chunker.chunk_text(document["text"])
            )

            if expected == 0 or collection.count() != expected:

                skipped.append({
                    "source": source_id,
                    "reason": "incomplete_index"
                })

                continue

            active.append((collection, document))

        if not active:
            return {
                "matches": [],
                "skipped": skipped
            }

        query_vector = embedding_engine.embed(query)

        matches = []

        for collection, document in active:

            results = collection.query(
                query_embeddings=[query_vector],
                n_results=min(
                    self.top_k,
                    collection.count()
                ),
                include=[
                    "documents",
                    "metadatas",
                    "distances"
                ]
            )

            original = document["text"]
            word_offsets = [m.span() for m in re.finditer(r"\S+", original)]
            for i, text in enumerate(
                results["documents"][0]
            ):

                similarity = (
                    1 - results["distances"][0][i]
                )

                metadata = results["metadatas"][0][i]

                if (
                    similarity >= self.min_similarity
                    and metadata["content_hash"]
                    == document["content_hash"]
                ):

                    first = metadata["chunk_index"] * (chunker.chunk_size - chunker.overlap)
                    last = min(first + chunker.chunk_size, len(word_offsets))
                    excerpt = original[word_offsets[first][0]:word_offsets[last - 1][1]] \
                        if 0 <= first < last else text
                    if " ".join(excerpt.split()) != text:
                        excerpt = text
                    matches.append({
                        "text": text,
                        "structured_text": excerpt,
                        "similarity": similarity,
                        "metadata": metadata,
                        "retrieved_at":
                            document["retrieved_at"]
                    })

        matches.sort(
            key=lambda item: item["similarity"],
            reverse=True
        )

        return {
            "matches": matches[:self.top_k],
            "skipped": skipped
        }


active_retriever = ActiveRetriever()
