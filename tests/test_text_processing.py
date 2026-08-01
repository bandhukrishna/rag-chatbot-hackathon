"""Unit tests for text processing utilities."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services import text_processing


def test_normalize_whitespace():
    raw = "Hello\u00a0world\r\n  second\tline\n\n\n\nthird"
    out = text_processing.normalize_whitespace(raw)
    assert "Hello world" in out
    assert "second line" in out
    assert "third" in out
    assert "\n\n\n" not in out


def test_remove_headers_footers():
    raw = "Page 1 of 10\n\nBody text starts here.\n\n5\n\n"
    out = text_processing.remove_headers_footers(raw)
    assert "Body text starts here" in out
    assert "Page 1" not in out


def test_unicode_normalization():
    out = text_processing.to_unicode("Caf\u00e9")
    assert out == "Café"


def test_clean_text_pipeline():
    raw = "\u200bPage 2\n\n  This   is   a   clean   sentence.   \n\n2024"
    out = text_processing.clean_text(raw)
    assert "This is a clean sentence." in out
