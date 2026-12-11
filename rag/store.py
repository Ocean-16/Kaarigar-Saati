
from pathlib import Path


DB_PATH = Path(__file__).parent / "vector_store"


class VectorStore:

    def __init__(self, collection_name="saati_knowledge"):

        import chromadb
        self.client = chromadb.PersistentClient(
            path=str(DB_PATH)
        )

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=None,
            configuration={
                "hnsw": {
                    "space": "cosine"
                }
            }
        )

    def store(self, ids, documents, embeddings, metadata):

        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadata
        )

    def search(self, query_embedding, top_k=3):

        count = self.collection.count()

        if count == 0:
            return []

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, count),
            include=[
                "documents",
                "metadatas",
                "distances"
            ]
        )

        matches = []

        for i, document in enumerate(results["documents"][0]):

            matches.append({
                "id": results["ids"][0][i],
                "text": document,
                "metadata": results["metadatas"][0][i],
                "similarity": 1 - results["distances"][0][i]
            })

        return matches

    def count(self):

        return self.collection.count()
