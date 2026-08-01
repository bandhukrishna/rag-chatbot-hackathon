"""FastAPI application entrypoint for the RAG chatbot."""

from __future__ import annotations

import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings
from app.core.logging import get_logger, setup_logging
from app.services import ingestion
from app.services.vector_store import vector_store

setup_logging()
logger = get_logger(__name__)

app = FastAPI(
    title="RAG Chatbot API",
    description="Retrieval-Augmented Generation chatbot over local PDFs.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


def _startup_ingest() -> None:
    """Ingest PDFs on startup (in a thread so the API comes up fast)."""
    try:
        loaded = vector_store.load_if_present()
        if loaded:
            logger.info("Vector store reloaded from disk; verifying state")
            if not ingestion.sources_changed(ingestion.discover_pdfs()):
                logger.info("Index is current; skipping ingestion")
                return
            logger.info("Source PDFs changed; rebuilding affected files")
        result = ingestion.ingest_all(force=not loaded)
        logger.info("Startup ingestion result: %s", result)
    except Exception as exc:  # pragma: no cover
        logger.error("Startup ingestion failed: %s", exc)


@app.on_event("startup")
def on_startup() -> None:
    if settings.auto_ingest_on_startup:
        thread = threading.Thread(target=_startup_ingest, daemon=True, name="startup-ingest")
        thread.start()


@app.get("/")
def root() -> dict:
    return {
        "name": "RAG Chatbot API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "chat": "POST /chat",
        "ingest": "POST /ingest",
        "documents": "/documents",
        "metrics": "/metrics",
    }
