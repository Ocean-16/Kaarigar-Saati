
class DocumentChunker:

    def __init__(self, chunk_size=200, overlap=40):

        if chunk_size <= 0:
            raise ValueError("Invalid chunk size")

        if not 0 <= overlap < chunk_size:
            raise ValueError("Invalid overlap")

        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_text(self, text):

        words = text.split()

        chunks = []
        start = 0

        while start < len(words):

            end = min(
                start + self.chunk_size,
                len(words)
            )

            chunk = " ".join(words[start:end])

            chunks.append(chunk)

            if end == len(words):
                break

            start = end - self.overlap

        return chunks


chunker = DocumentChunker()
