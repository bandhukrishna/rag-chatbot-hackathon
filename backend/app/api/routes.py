"""API routes for the RAG chatbot."""

from __future__ import annotations

import json
import time
from collections import deque
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.api.schemas import (
    ChatRequest,
    DocumentInfo,
    HealthResponse,
    IngestRequest,
    MetricsResponse,
)
from app.core.config import settings
from app.core.logging import get_logger
from app.services import ingestion, ocr, retrieval
from app.services.embeddings import get_model_name
from app.services.generation import generation_service
from app.services.vector_store import vector_store

logger = get_logger(__name__)

router = APIRouter()

VERSION = "1.0.0"

# Simple in-memory latency tracking for the metrics endpoint.
_latency_window = deque(maxlen=200)


def _record_latency(label: str, seconds: float) -> None:
    _latency_window.append({"label": label, "seconds": seconds})


def _latency_stats() -> dict[str, Any]:
    if not _latency_window:
        return {"samples": 0}
    times = [d["seconds"] for d in _latency_window]
    return {
        "samples": len(times),
        "avg_seconds": round(sum(times) / len(times), 3),
        "min_seconds": round(min(times), 3),
        "max_seconds": round(max(times), 3),
    }


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        documents_indexed=len(vector_store.documents()),
        chunks_indexed=vector_store.count,
        embedding_model=get_model_name(),
        llm_provider=generation_service.provider,
        llm_model=generation_service.model,
        vector_store_loaded=vector_store.is_loaded,
        ocr_available=ocr.ocr_available(),
        version=VERSION,
    )


@router.get("/documents", response_model=list[DocumentInfo])
def documents() -> list[DocumentInfo]:
    return [DocumentInfo(**d) for d in vector_store.documents()]


@router.get("/metrics", response_model=MetricsResponse)
def metrics() -> MetricsResponse:
    return MetricsResponse(
        documents=vector_store.documents(),
        total_chunks=vector_store.count,
        total_documents=len(vector_store.documents()),
        index_state=vector_store.load_state(),
        latency_stats=_latency_stats(),
        ingestion={
            "data_dir": str(settings.data_dir),
            "pdf_files_found": len(ingestion.discover_pdfs()),
        },
    )


@router.post("/ingest")
def ingest(req: IngestRequest | None = None) -> dict[str, Any]:
    force = bool(req.force) if req else False
    start = time.perf_counter()
    result = ingestion.ingest_all(force=force)
    elapsed = time.perf_counter() - start
    _record_latency("ingest", elapsed)
    result["elapsed_seconds"] = round(elapsed, 3)
    result["total_chunks"] = vector_store.count
    return result


# ----------------------------------------------------------------------
# Chat (SSE streaming)
# ----------------------------------------------------------------------
def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/chat")
async def chat(req: ChatRequest) -> StreamingResponse:
    query = req.message.strip()
    if not query:
        raise HTTPException(status_code=400, detail="message must not be empty")

    start = time.perf_counter()
    top_k = req.top_k or settings.top_k

    retrieved = retrieval.retrieve(
        query, top_k=top_k, threshold=req.similarity_threshold
    )

    if not retrieved:
        # Still stream a helpful message with empty citations.
        async def empty_stream():
            yield _sse("meta", {"retrieved": [], "citations": []})
            yield _sse(
                "answer",
                (
                    "I could not find enough relevant evidence in the ingested "
                    "documents to answer this question. Try rephrasing it or ask "
                    "about the topics in the loaded PDFs."
                ),
            )
            yield _sse("done", {"elapsed_seconds": round(time.perf_counter() - start, 3)})

        return StreamingResponse(
            empty_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    citations = [
        {
            "chunk_id": r["chunk_id"],
            "document_id": r["document_id"],
            "filename": r["filename"],
            "page_number": r["page_number"],
            "chunk_index": r["chunk_index"],
            "score": round(r["score"], 4),
            "text": r["text"],
        }
        for r in retrieved
    ]
    sources = {}
    for r in retrieved:
        sources.setdefault(r["filename"], []).append(r["page_number"])
    source_list = [
        {"filename": f, "pages": sorted(set(pages))} for f, pages in sources.items()
    ]

    def event_stream():
        # Send retrieval metadata first so the UI can render the panel instantly.
        yield _sse(
            "meta",
            {
                "retrieved": [
                    {k: r[k] for k in ("chunk_id", "document_id", "filename", "page_number", "score", "text")}
                    for r in retrieved
                ],
                "citations": citations,
                "sources": source_list,
            },
        )
        try:
            for token in generation_service.stream_answer(query, retrieved):
                yield _sse("token", token)
        except Exception as exc:  # pragma: no cover
            logger.error("Generation stream failed: %s", exc)
            yield _sse(
                "token",
                "Sorry, an error occurred while generating the answer.",
            )
        elapsed = round(time.perf_counter() - start, 3)
        _record_latency("chat", elapsed)
        yield _sse("done", {"elapsed_seconds": elapsed, "citation_count": len(citations)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
