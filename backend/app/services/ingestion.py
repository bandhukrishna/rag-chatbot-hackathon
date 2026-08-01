"""PDF ingestion pipeline.

Discovers every PDF under ``data/pdfs`` (no filenames are hard-coded), extracts
text (PyMuPDF -> pdfplumber -> pypdf fallback chain), runs OCR only on pages
that look scanned, cleans and chunks the text, embeds in batches, and updates
the FAISS index.  The index is only rebuilt when source PDFs change (tracked
via a state file holding name/size/mtime/sha1 per file).
"""

from __future__ import annotations

import hashlib
import re
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from app.core.config import settings
from app.core.logging import get_logger
from app.services import chunking, embeddings, ocr, text_processing
from app.services.vector_store import vector_store

logger = get_logger(__name__)

PDF_SUFFIXES = {".pdf"}


class PDFParseError(Exception):
    pass


# ----------------------------------------------------------------------
# File discovery & fingerprinting
# ----------------------------------------------------------------------
def discover_pdfs(data_dir: Path | None = None) -> list[Path]:
    """Return every PDF under the data directory, sorted by name."""
    data_dir = Path(data_dir or settings.data_dir)
    if not data_dir.exists():
        logger.warning("Data dir %s does not exist", data_dir)
        return []
    files = [p for p in data_dir.rglob("*") if p.suffix.lower() in PDF_SUFFIXES and p.is_file()]
    return sorted(files)


def sha1_file(path: Path, block_size: int = 1 << 20) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            block = f.read(block_size)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def fingerprint_file(path: Path) -> dict:
    stat = path.stat()
    return {
        "path": str(path),
        "name": path.name,
        "size": stat.st_size,
        "mtime": stat.st_mtime,
        "sha1": sha1_file(path),
    }


def source_fingerprints(files: list[Path]) -> list[dict]:
    return [fingerprint_file(p) for p in files]


def sources_changed(files: list[Path]) -> bool:
    """Compare current files against the persisted state."""
    current = source_fingerprints(files)
    state = vector_store.load_state()
    if not state or "sources" not in state:
        return bool(current)
    return state.get("sources") != current


# ----------------------------------------------------------------------
# Text extraction
# ----------------------------------------------------------------------
def _extract_with_fitz(path: Path) -> list[tuple[int, str]]:
    import fitz  # PyMuPDF

    pages: list[tuple[int, str]] = []
    doc = fitz.open(path)
    for page in doc:
        pages.append((page.number + 1, page.get_text("text") or ""))
    doc.close()
    return pages


def _extract_with_pdfplumber(path: Path) -> list[tuple[int, str]]:
    import pdfplumber

    pages: list[tuple[int, str]] = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            pages.append((i, text))
    return pages


def _extract_with_pypdf(path: Path) -> list[tuple[int, str]]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return [(i + 1, (page.extract_text() or "")) for i, page in enumerate(reader.pages)]


def extract_text(path: Path) -> list[tuple[int, str]]:
    """Extract per-page text using the fallback chain."""
    errors = []
    for extractor in (_extract_with_fitz, _extract_with_pdfplumber, _extract_with_pypdf):
        try:
            pages = extractor(path)
            if pages:
                return pages
        except Exception as exc:
            errors.append(f"{extractor.__name__}: {exc}")
    raise PDFParseError(f"All extractors failed for {path.name}: {'; '.join(errors)}")


def _full_text(pages: list[tuple]) -> str:
    return "\n\n".join(page[-1] for page in pages)


# ----------------------------------------------------------------------
# Per-document ingestion
# ----------------------------------------------------------------------
def _clean_page_text(raw: str) -> str:
    return text_processing.clean_text(raw)


def ingest_document(
    path: Path,
    *,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Extract, clean, chunk and embed a single PDF. Returns a report dict."""
    name = path.name
    logger.info("Ingesting %s", name)

    pdf_bytes = path.read_bytes()

    pages = extract_text(path)

    # Determine if OCR is needed for scanned pages.
    ocr_pages = 0
    cleaned_pages: list[tuple[int, str, str]] = []  # (page_no, method, text)
    for page_no, raw in pages:
        cleaned = _clean_page_text(raw)
        if ocr.needs_ocr(cleaned) and ocr.ocr_available():
            logger.info("Page %d of %s looks scanned; running OCR", page_no, name)
            ocr_text = ocr.ocr_page(pdf_bytes, page_no - 1)
            ocr_cleaned = _clean_page_text(ocr_text)
            if len(ocr_cleaned) > len(cleaned):
                cleaned = ocr_cleaned
                ocr_pages += 1
                method = "ocr"
            else:
                method = "text"
        else:
            method = "text"
        if cleaned:
            cleaned_pages.append((page_no, method, cleaned))

    document_id = hashlib.sha1(
        f"{name}:{path.stat().st_size}:{path.stat().st_mtime}".encode()
    ).hexdigest()[:12]

    # Language detection over the whole document.
    doc_text = _full_text(cleaned_pages)
    language = text_processing.detect_language(doc_text)

    # Chunking.
    all_chunks: list[chunking.Chunk] = []
    for page_no, method, text in cleaned_pages:
        page_chunks = chunking.chunk_document(
            text,
            document_id=document_id,
            filename=name,
            page_number=page_no,
            target_tokens=settings.chunk_tokens,
            overlap_ratio=settings.chunk_overlap_ratio,
        )
        for c in page_chunks:
            c.metadata["language"] = language
            c.metadata["extraction_method"] = method
        all_chunks.extend(page_chunks)

    logger.info("%s: %d pages, %d chunks", name, len(cleaned_pages), len(all_chunks))

    if all_chunks:
        texts = [c.text for c in all_chunks]
        vectors = embeddings.embed_texts(texts)
        metadata = []
        for c in all_chunks:
            meta = dict(c.metadata)
            meta["text"] = c.text
            metadata.append(meta)
        vector_store.add(vectors, metadata)

    if progress:
        progress(f"done {name}: {len(all_chunks)} chunks, {ocr_pages} OCR pages")

    return {
        "filename": name,
        "document_id": document_id,
        "pages": len(cleaned_pages),
        "chunks": len(all_chunks),
        "ocr_pages": ocr_pages,
        "language": language,
    }


def ingest_all(
    files: list[Path] | None = None,
    *,
    force: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Ingest all PDFs. Incremental when not forced (only changed files)."""
    files = files if files is not None else discover_pdfs()
    reports: list[dict] = []
    skipped = 0

    if not files:
        logger.warning("No PDFs found in %s", settings.data_dir)

    if force or not vector_store.is_loaded:
        # Full rebuild of everything.
        vector_store.rebuild(
            embeddings.embed_texts([]),
            [],
        )
        targets = files
    else:
        # Incremental: only embed files whose fingerprint changed.
        state = vector_store.load_state() or {}
        prev = {s["sha1"]: s for s in state.get("sources", [])}
        targets = []
        for f in files:
            fp = fingerprint_file(f)
            if fp["sha1"] not in prev:
                targets.append(f)
            else:
                skipped += 1
        if not targets and state.get("sources", []) == source_fingerprints(files):
            logger.info("Index is up to date (%d files unchanged)", skipped)
            return {"reports": [], "skipped": skipped, "status": "up_to_date"}

    logger.info("Ingesting %d file(s) (skipping %d unchanged)", len(targets), skipped)

    def _run(f: Path) -> dict:
        try:
            return ingest_document(f, progress=progress)
        except Exception as exc:
            logger.error("Failed to ingest %s: %s", f.name, exc)
            return {"filename": f.name, "error": str(exc)}

    max_workers = min(4, len(targets) or 1)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_run, f): f for f in targets}
        for fut in as_completed(futures):
            f = futures[fut]
            try:
                report = fut.result()
            except Exception as exc:  # pragma: no cover
                report = {"filename": f.name, "error": str(exc)}
            reports.append(report)

    if reports and vector_store.count > 0:
        vector_store.persist()
        vector_store.save_state(source_fingerprints(files))

    return {
        "reports": reports,
        "skipped": skipped,
        "status": "ok",
        "total_chunks": vector_store.count,
    }
