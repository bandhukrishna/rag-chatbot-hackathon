"""Chunking of cleaned page text into overlapping token-sized chunks."""

from __future__ import annotations

import hashlib
import uuid
import warnings
from dataclasses import dataclass, field

warnings.filterwarnings("ignore", message=".*tokenizer.*")

try:
    from transformers import AutoTokenizer

    _TOKENIZER = None
except Exception:  # pragma: no cover
    _TOKENIZER = None


@dataclass
class Chunk:
    text: str
    metadata: dict = field(default_factory=dict)

    @property
    def chunk_id(self) -> str:
        return self.metadata.get("chunk_id", "")

    def to_dict(self) -> dict:
        return {"text": self.text, "metadata": self.metadata}


def _simple_token_count(text: str) -> int:
    """Fast token estimate when a real tokenizer is unavailable."""
    return max(1, len(text) // 4)


def _get_tokenizer():
    global _TOKENIZER
    if _TOKENIZER is not None:
        return _TOKENIZER
    try:
        _TOKENIZER = AutoTokenizer.from_pretrained(
            "sentence-transformers/all-MiniLM-L6-v2"
        )
    except Exception:
        _TOKENIZER = False
    return _TOKENIZER


def count_tokens(text: str) -> int:
    tok = _get_tokenizer()
    if tok:
        try:
            return len(tok.encode(text))
        except Exception:
            pass
    return _simple_token_count(text)


def _build_chunk(
    sentences: list[str],
    document_id: str,
    filename: str,
    page_number: int,
    chunk_index: int,
) -> Chunk:
    text = " ".join(sentences).strip()
    chunk_id = hashlib.sha1(
        f"{document_id}:{page_number}:{chunk_index}".encode()
    ).hexdigest()[:12]
    metadata = {
        "filename": filename,
        "page_number": page_number,
        "chunk_id": chunk_id,
        "document_id": document_id,
        "chunk_index": chunk_index,
    }
    return Chunk(text=text, metadata=metadata)


def chunk_document(
    text: str,
    *,
    document_id: str,
    filename: str,
    page_number: int,
    target_tokens: int = 800,
    overlap_ratio: float = 0.2,
) -> list[Chunk]:
    """Split *one page's* cleaned text into overlapping chunks.

    Overlap is implemented by allowing the previous chunk's tail sentences to
    appear again at the start of the next chunk when the previous chunk did
    not end exactly on the overlap boundary.
    """
    if not text:
        return []

    # Split into sentences keeping the separators.
    parts = _split_sentences(text)
    if not parts:
        return []

    overlap_tokens = max(0, int(target_tokens * overlap_ratio))
    chunks: list[Chunk] = []
    chunk_index = 0

    sentences_in_chunk: list[str] = []
    tokens_in_chunk = 0

    def flush() -> None:
        nonlocal chunk_index, sentences_in_chunk, tokens_in_chunk
        if not sentences_in_chunk:
            return
        chunks.append(
            _build_chunk(
                sentences_in_chunk,
                document_id,
                filename,
                page_number,
                chunk_index,
            )
        )
        chunk_index += 1
        sentences_in_chunk = []
        tokens_in_chunk = 0

    # Rolling window with sentence-level overlap.
    window: list[str] = []
    window_tokens = 0

    for part in parts:
        tok = count_tokens(part)
        if window and window_tokens + tok > target_tokens:
            chunks.append(
                _build_chunk(
                    window,
                    document_id,
                    filename,
                    page_number,
                    chunk_index,
                )
            )
            chunk_index += 1
            # Keep the trailing portion of the window for overlap.
            kept: list[str] = []
            kept_tokens = 0
            for s in reversed(window):
                st = count_tokens(s)
                if kept_tokens + st > overlap_tokens:
                    break
                kept.insert(0, s)
                kept_tokens += st
            window = kept
            window_tokens = kept_tokens
        window.append(part)
        window_tokens += tok

    if window:
        chunks.append(
            _build_chunk(
                window,
                document_id,
                filename,
                page_number,
                chunk_index,
            )
        )

    # Merge chunks that are still over-sized (very long sentences).
    merged: list[Chunk] = []
    for c in chunks:
        if count_tokens(c.text) > target_tokens * 1.3 and merged:
            merged[-1].text = f"{merged[-1].text} {c.text}"
            merged[-1].metadata["chunk_id"] = hashlib.sha1(
                f"{document_id}:{page_number}:{len(merged) - 1}".encode()
            ).hexdigest()[:12]
        else:
            merged.append(c)

    return merged


def _split_sentences(text: str) -> list[str]:
    """Split text into sentence-ish parts, preserving leading/trailing space."""
    import re

    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]
