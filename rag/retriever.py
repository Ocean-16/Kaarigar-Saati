
from rag.embeddings import embedding_engine
from rag.store import VectorStore


class Retriever:

    def __init__(
        self,
        store=None,
        top_k=3,
        min_similarity=0.45
    ):

        self.store = (
            store if store is not None
            else VectorStore()
        )

        self.top_k = top_k
        self.min_similarity = min_similarity

    def retrieve(self, query):

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query cannot be empty")

        query_vector = embedding_engine.embed(query)

        results = self.store.search(
            query_embedding=query_vector,
            top_k=self.top_k
        )

        relevant_results = [
            result
            for result in results
            if result["similarity"] >= self.min_similarity
        ]

        return sorted(
            relevant_results,
            key=lambda result: result["similarity"],
            reverse=True
        )

    def build_context(self, results):

        context = []

        for index, result in enumerate(results, 1):

            source = result["metadata"].get(
                "source",
                "Unknown source"
            )

            context.append(
                f"[Source {index}]\n"
                f"Document: {source}\n"
                f"Content: {result['text']}"
            )

        return "\n\n".join(context)
