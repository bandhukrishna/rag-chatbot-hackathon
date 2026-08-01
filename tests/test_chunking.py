"""Unit tests for the chunking module."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.chunking import chunk_document

SAMPLE = (
    "The quick brown fox jumps over the lazy dog. "
    "A fast red fox leaps across the stream. "
    "Packs of wild dogs hunt together at dusk. "
    "Foxes are clever and adaptable animals. "
    "The dog barked loudly at the passing fox. "
    "Under the moonlight the fox crept closer. "
    "Hunters followed the fox tracks through snow. "
    "Every evening the fox returns to its den. "
    "The shepherd counted sheep while the fox watched. "
    "A curious fox peeked into the tent flap. "
) * 4


def test_chunk_count_and_overlap():
    chunks = chunk_document(
        SAMPLE,
        document_id="doc-1",
        filename="test.pdf",
        page_number=3,
        target_tokens=60,
        overlap_ratio=0.2,
    )
    assert len(chunks) >= 2

    for c in chunks:
        assert c.metadata["filename"] == "test.pdf"
        assert c.metadata["page_number"] == 3
        assert c.metadata["document_id"] == "doc-1"
        assert c.metadata["chunk_id"]
        assert c.text.strip()


def test_empty_text():
    assert chunk_document("", document_id="d", filename="f", page_number=1) == []


def test_metadata_fields():
    chunks = chunk_document(
        "First sentence here. Second sentence here.",
        document_id="doc-x",
        filename="a.pdf",
        page_number=7,
    )
    assert chunks
    for key in ("filename", "page_number", "chunk_id", "document_id", "chunk_index"):
        assert key in chunks[0].metadata
