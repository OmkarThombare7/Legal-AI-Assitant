from collections import Counter
from dataclasses import dataclass
import math
import re
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def split_text_recursively(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    separators: tuple[str, ...] = ("\n\n", "\n", ". ", " ", ""),
) -> list[str]:
    """Split text into overlapping chunks preferring natural boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    step_floor = max(1, chunk_size - chunk_overlap)

    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            split_pos = -1
            search_start = start + max(1, chunk_size // 2)
            for sep in separators:
                if not sep:
                    continue
                pos = cleaned.rfind(sep, search_start, end)
                if pos != -1:
                    split_pos = pos + len(sep)
                    break
            if split_pos > start:
                end = split_pos

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(cleaned):
            break
        start = max(start + step_floor, end - chunk_overlap)

    return chunks


@dataclass
class DocumentChunk:
    chunk_id: int
    source: str
    page: int
    text: str


class DocumentRAGIndex:
    """Lightweight pure-Python BM25 + TF-IDF index over chunked document sections."""

    def __init__(self, chunks: list[DocumentChunk]):
        self.chunks = chunks
        self._doc_tokens: list[list[str]] = [_tokenize(c.text) for c in chunks]
        self._doc_tfs: list[Counter[str]] = [Counter(tokens) for tokens in self._doc_tokens]
        self._doc_lens: list[int] = [len(tokens) for tokens in self._doc_tokens]
        self._avg_len: float = (
            sum(self._doc_lens) / len(self._doc_lens) if self._doc_lens else 1.0
        )

        df: Counter[str] = Counter()
        for tf in self._doc_tfs:
            for term in tf:
                df[term] += 1

        n_docs = len(chunks)
        self._idf: dict[str, float] = {
            term: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def retrieve(self, query: str, top_k: int = 5) -> list[tuple[DocumentChunk, float]]:
        """Return the top_k most relevant chunks and normalized BM25 scores."""
        if not self.chunks or not query.strip():
            return []

        query_tokens = _tokenize(query)
        if not query_tokens:
            return [(c, 0.0) for c in self.chunks[: min(top_k, len(self.chunks))]]

        k1 = 1.5
        b = 0.75
        scored: list[tuple[int, float]] = []

        for idx, tf in enumerate(self._doc_tfs):
            doc_len = self._doc_lens[idx]
            if doc_len == 0:
                continue
            score = 0.0
            for term in query_tokens:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                idf = self._idf.get(term, 0.0)
                denom = freq + k1 * (1.0 - b + b * (doc_len / self._avg_len))
                score += idf * ((freq * (k1 + 1.0)) / denom)
            if score > 0.0:
                scored.append((idx, score))

        if not scored:
            k = min(top_k, len(self.chunks))
            return [(self.chunks[i], 0.0) for i in range(k)]

        scored.sort(key=lambda item: item[1], reverse=True)
        max_score = scored[0][1] or 1.0
        k = min(top_k, len(scored))
        return [(self.chunks[idx], score / max_score) for idx, score in scored[:k]]


def chunk_sections(
    sections: list[dict[str, Any]],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[DocumentChunk]:
    """Split page-level sections into overlapping chunks preserving metadata."""
    chunks: list[DocumentChunk] = []
    chunk_id = 0
    for sec in sections:
        text = (sec.get("text") or "").strip()
        if not text:
            continue
        source = sec.get("source", "document")
        page = int(sec.get("page", 1))
        for piece in split_text_recursively(
            text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        ):
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    source=source,
                    page=page,
                    text=piece,
                )
            )
            chunk_id += 1

    return chunks


def build_rag_index(
    sections: list[dict[str, Any]],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> DocumentRAGIndex | None:
    """Create a lightweight BM25 index from extracted document sections."""
    chunks = chunk_sections(sections, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if not chunks:
        return None
    return DocumentRAGIndex(chunks=chunks)
