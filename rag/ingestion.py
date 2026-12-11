
import hashlib
from pathlib import Path

from rag.embeddings import embedding_engine
from rag.chunking import chunker
from rag.store import VectorStore


KNOWLEDGE_PATH = Path(__file__).parent / "knowledge"

SUPPORTED_FORMATS = {".txt", ".md"}


class DocumentIngestion:

    def __init__(self, store=None):

        self.store = (
            store if store is not None
            else VectorStore()
        )

    def ingest_file(self, file_path, source=None):

        path = Path(file_path)

        if path.suffix.lower() not in SUPPORTED_FORMATS:
            raise ValueError("Unsupported file format")

        text = path.read_text(encoding="utf-8")

        chunks = chunker.chunk_text(text)

        if not chunks:
            return 0

        source = source or path.name

        embeddings = embedding_engine.embed_batch(chunks)

        ids = []
        metadata = []

        for index, chunk in enumerate(chunks):

            identifier = f"{source}:{index}"

            chunk_id = hashlib.sha256(
                identifier.encode("utf-8")
            ).hexdigest()

            ids.append(chunk_id)

            metadata.append({
                "source": source,
                "title": path.stem,
                "chunk_index": index,
                "embedding_model": embedding_engine.model
            })

        self.store.store(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadata=metadata
        )

        print(f"Ingested: {source}")
        print(f"Chunks stored: {len(chunks)}")

        return len(chunks)

    def ingest_directory(self, directory=KNOWLEDGE_PATH):

        directory = Path(directory)

        total = 0

        for path in sorted(directory.rglob("*")):

            if (
                path.is_file()
                and path.suffix.lower() in SUPPORTED_FORMATS
            ):

                source = path.relative_to(directory).as_posix()

                total += self.ingest_file(path, source)

        print(f"\nTotal chunks ingested: {total}")

        return total


if __name__ == "__main__":

    ingestion = DocumentIngestion()
    ingestion.ingest_directory()
