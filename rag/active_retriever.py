
import re


from rag.source_registry import registry
from rag.indexer import indexer
from rag.embeddings import embedding_engine
from rag.chunking import chunker
from rag.store import DB_PATH
from rag.hybrid_ranker import HybridRanker
import hashlib
import logging


class ActiveRetriever:

    def __init__(
        self,
        knowledge_indexer=None,
        top_k=12,
        min_similarity=0.45,
        index_path=DB_PATH,
    ):

        self.indexer = (
            knowledge_indexer
            if knowledge_indexer is not None
            else indexer
        )

        self.verifier = self.indexer.verifier
        self.top_k = top_k
        self.min_similarity = min_similarity
        self.index_path = index_path

        self.client = None
        self._client_initialized = False

    def _open_index(self):
        if self._client_initialized:
            return
        self._client_initialized = True
        try:
            import chromadb
            self.client = chromadb.PersistentClient(path=str(self.index_path))
        except Exception:
            logging.warning("Could not open approved vector index; using reviewed text")

    def retrieve(self, query, source_ids=None):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Empty query")
        self._open_index()
        ranker = HybridRanker(min_similarity=self.min_similarity)
        matches, skipped = [], []
        try:
            collections = ({getattr(c, "name", c) for c in self.client.list_collections()}
                           if self.client is not None else set())
        except Exception:
            logging.warning("Approved vector index unavailable; using reviewed text")
            collections = set()
        try:
            query_vector = embedding_engine.embed(query) if collections else None
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            query_vector = None
        for source in registry.list_sources():
            source_id = source.source_id
            if source_ids is not None and source_id not in source_ids:
                continue
            try:
                document = self.verifier.get_approved(source_id)
                if not document:
                    continue
                original = document["text"]
                if (hashlib.sha256(original.encode()).hexdigest() != document["content_hash"]
                        or not registry.is_allowed(source, document["url"])):
                    raise ValueError("Invalid reviewed document")
                chunks = chunker.chunk_text(original)
                if not chunks:
                    continue
                lexical = ranker.lexical_scores(query, chunks)
                lexical_ids = sorted(range(len(chunks)), key=lambda i: lexical[i], reverse=True)
                selected = {i: -1.0 for i in lexical_ids[:self.top_k] if lexical[i] > 0}
                name = self.indexer.collection_name(document)
                if query_vector is not None and name in collections:
                    try:
                        collection = self.client.get_collection(name=name, embedding_function=None)
                        if collection.count() != len(chunks):
                            raise ValueError("Incomplete index")
                        result = collection.query(query_embeddings=[query_vector],
                            n_results=min(self.top_k, len(chunks)),
                            include=["documents", "metadatas", "distances"])
                        for text, meta, distance in zip(result["documents"][0],
                                result["metadatas"][0], result["distances"][0], strict=True):
                            i = meta.get("chunk_index")
                            if (type(i) is int and 0 <= i < len(chunks)
                                    and meta.get("content_hash") == document["content_hash"]
                                    and text == chunks[i]):
                                selected[i] = float(1 - distance)
                    except Exception:
                        logging.warning("Approved vector lookup failed; using lexical matches")
                        skipped.append({"source": source_id, "reason": "vector_lookup_failed"})
                offsets = [m.span() for m in re.finditer(r"\S+", original)]
                for i, similarity in selected.items():
                    first = i * (chunker.chunk_size - chunker.overlap)
                    last = min(first + chunker.chunk_size, len(offsets))
                    excerpt = original[offsets[first][0]:offsets[last - 1][1]]
                    matches.append({"text": chunks[i], "structured_text": excerpt,
                        "similarity": similarity, "metadata": {
                            "source": source_id, "title": document["title"],
                            "url": document["url"], "content_hash": document["content_hash"],
                            "chunk_index": i, "embedding_model": embedding_engine.model,
                        }, "retrieved_at": document["retrieved_at"]})
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                skipped.append({"source": source_id, "reason": "invalid_approved_document"})
        return {"matches": ranker.rank(query, matches, top_k=self.top_k), "skipped": skipped}


active_retriever = ActiveRetriever()
