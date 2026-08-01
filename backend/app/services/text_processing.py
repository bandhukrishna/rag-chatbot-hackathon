"""Text cleaning and normalization utilities for extracted PDF text."""

from __future__ import annotations

import re
import unicodedata

try:
    from langdetect import detect_langs

    _LANGDETECT_OK = True
except Exception:  # pragma: no cover - optional dependency
    _LANGDETECT_OK = False

# Common running headers/footers: page numbers, "Page X of Y", document
# titles repeated at the top of every page, and stray decorative lines.
_HEADER_FOOTER_PATTERNS = [
    re.compile(r"^\s*Page\s+\d+\s+(of\s+\d+)?\s*$", re.IGNORECASE),
    re.compile(r"^\s*\d+\s*/\s*\d+\s*$"),
    re.compile(r"^\s*[-–—_=]{3,}\s*$"),
    re.compile(r"^\s*[·•*]{3,}\s*$"),
    re.compile(r"^\s*(\d{1,3}\s*)$"),  # lone page numbers
    re.compile(r"^\s*(CHAPTER|Chapter|PART|Part|Section|Appendix)\s+\d+.*$"),
    re.compile(r"^\s*(www\.)?[\w.-]+\.(com|org|net|edu)\s*$", re.IGNORECASE),
    re.compile(r"^\s*©\s*\d{4}.*$", re.IGNORECASE),
    re.compile(r"^\s*ISBN[\s:]*[\d\-X]+.*$", re.IGNORECASE),
    re.compile(r"^\s*{\s*[\d\s,]+\s*}\s*$"),
]

# Non-breaking space and other unicode whitespace.
_WHITESPACE_TRANSLATION = dict.fromkeys(
    (ord(c) for c in "\u00a0\u2007\u202f\u3000\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2008\u2009\u200a\u205f\u1680"),
    " ",
)


def to_unicode(text: str) -> str:
    """Normalize unicode (NFKC) so visually similar chars are comparable."""
    return unicodedata.normalize("NFKC", text or "")


def normalize_whitespace(text: str) -> str:
    text = text.translate(_WHITESPACE_TRANSLATION)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse horizontal whitespace, keep paragraph breaks.
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def remove_headers_footers(text: str, *, min_line_len: int = 3) -> str:
    """Drop lines that look like running headers/footers.

    Simple heuristic: a line shorter than the page body width that matches
    a header/footer pattern, or a repeated line that appears on many pages
    (callers can pass a document-level frequency map via ``_freq`` later).
    """
    lines = text.splitlines()
    kept = []
    for line in lines:
        stripped = line.strip()
        if len(stripped) < min_line_len and stripped:
            continue
        if any(p.match(stripped) for p in _HEADER_FOOTER_PATTERNS):
            continue
        kept.append(line)
    return "\n".join(kept)


def clean_text(text: str) -> str:
    """Full cleaning pipeline for one page of extracted text."""
    if not text:
        return ""
    text = to_unicode(text)
    text = remove_headers_footers(text)
    text = normalize_whitespace(text)
    return text.strip()


def detect_language(text: str) -> str | None:
    """Detect the dominant language of a text sample, if possible."""
    if not _LANGDETECT_OK or not text:
        return None
    try:
        sample = text[:2000]
        langs = detect_langs(sample)
        if langs:
            return str(langs[0].lang)
    except Exception:
        return None
    return None
