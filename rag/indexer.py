
import hashlib

from rag.verification import verifier
from rag.embeddings import embedding_engine
from rag.chunking import chunker
from rag.store import VectorStore


class KnowledgeIndexer:

    def __init__(
        self,
        knowledge_verifier=None,
        prefix="saati_approved"
    ):

        self.verifier = (
            knowledge_verifier
            if knowledge_verifier is not None
            else verifier
        )

        self.prefix = prefix

    def collection_name(self, document):

        version = (
            f"{document['source_id']}:"
            f"{document['content_hash']}:"
            f"{embedding_engine.model}:"
            f"{chunker.chunk_size}:"
            f"{chunker.overlap}:v1"
        )

        identifier = hashlib.sha256(
            version.encode("utf-8")
        ).hexdigest()[:32]

        return f"{self.prefix}_{identifier}"

    def index_source(self, source_id):

        document = self.verifier.get_approved(
            source_id
        )

        if document is None:

            return {
                "source_id": source_id,
                "status": "not_approved",
                "chunks_indexed": 0
            }

        chunks = chunker.chunk_text(
            document["text"]
        )

        if not chunks:
            raise ValueError("No indexable content")

        name = self.collection_name(document)

        store = VectorStore(
            collection_name=name
        )

        if store.count() == len(chunks):

            return {
                "source_id": source_id,
                "status": "already_indexed",
                "collection": name,
                "chunks_indexed": 0,
                "total_chunks": len(chunks)
            }

        embeddings = embedding_engine.embed_batch(
            chunks
        )

        ids = []
        metadata = []

        for index, chunk in enumerate(chunks):

            ids.append(f"{source_id}_{index}")

            metadata.append({
                "source": source_id,
                "title": document["title"],
                "url": document["url"],
                "content_hash": document["content_hash"],
                "chunk_index": index,
                "embedding_model": embedding_engine.model
            })

        store.store(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadata=metadata
        )

        if store.count() != len(chunks):
            raise RuntimeError("Incomplete index")

        return {
            "source_id": source_id,
            "status": "indexed",
            "collection": name,
            "chunks_indexed": len(chunks),
            "total_chunks": store.count()
        }


indexer = KnowledgeIndexer()
