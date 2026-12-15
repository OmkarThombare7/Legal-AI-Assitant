from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import faiss
import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter


EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


@dataclass
class DocumentChunk:
    chunk_id: int
    source: str
    page: int
    text: str


@lru_cache(maxsize=1)
def _load_embedding_model():
    """Load the SentenceTransformer embedding model once per process."""
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception:
        return SentenceTransformer(EMBEDDING_MODEL_NAME)


class DocumentRAGIndex:
    """FAISS vector index over chunked document sections."""

    def __init__(self, chunks: list[DocumentChunk], index: faiss.IndexFlatIP, model: Any):
        self.chunks = chunks
        self.index = index
        self.model = model

    def retrieve(self, query: str, top_k: int = 5) -> list[tuple[DocumentChunk, float]]:
        """Return the top_k most relevant chunks and cosine similarity scores."""
        if not self.chunks or not query.strip():
            return []

        k = min(top_k, len(self.chunks))
        query_vec = self.model.encode([query], normalize_embeddings=True)
        query_vec = np.asarray(query_vec, dtype="float32")
        scores, indices = self.index.search(query_vec, k)

        results: list[tuple[DocumentChunk, float]] = []
        for idx, score in zip(indices[0], scores[0]):
            if 0 <= idx < len(self.chunks):
                results.append((self.chunks[idx], float(score)))
        return results


def chunk_sections(
    sections: list[dict[str, Any]],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[DocumentChunk]:
    """Split page-level sections into overlapping chunks preserving metadata."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[DocumentChunk] = []
    chunk_id = 0
    for sec in sections:
        text = (sec.get("text") or "").strip()
        if not text:
            continue
        source = sec.get("source", "document")
        page = int(sec.get("page", 1))
        for piece in splitter.split_text(text):
            cleaned = piece.strip()
            if cleaned:
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_id,
                        source=source,
                        page=page,
                        text=cleaned,
                    )
                )
                chunk_id += 1

    return chunks


def build_rag_index(
    sections: list[dict[str, Any]],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> DocumentRAGIndex | None:
    """Create a FAISS cosine-similarity index from extracted document sections."""
    chunks = chunk_sections(sections, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if not chunks:
        return None

    model = _load_embedding_model()
    embeddings = model.encode(
        [c.text for c in chunks],
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    embeddings = np.asarray(embeddings, dtype="float32")

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    return DocumentRAGIndex(chunks=chunks, index=index, model=model)
