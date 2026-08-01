"""Pydantic request/response schemas for the RAG API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"] = "user"
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="The user's question.")
    history: list[ChatMessage] = Field(
        default_factory=list, description="Prior turns for multi-turn context."
    )
    top_k: int | None = Field(default=None, ge=1, le=20)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    page_number: int | None
    chunk_index: int | None
    score: float
    text: str


class IngestRequest(BaseModel):
    force: bool = Field(default=False, description="Force a full rebuild.")


class DocumentInfo(BaseModel):
    document_id: str
    filename: str
    first_page: int | None = None
    last_page: int | None = None
    pages: list[int] = Field(default_factory=list)
    chunk_count: int


class HealthResponse(BaseModel):
    status: str
    documents_indexed: int
    chunks_indexed: int
    embedding_model: str | None = None
    llm_provider: str
    llm_model: str | None = None
    vector_store_loaded: bool
    ocr_available: bool
    version: str


class MetricsResponse(BaseModel):
    documents: list[dict[str, Any]]
    total_chunks: int
    total_documents: int
    index_state: dict[str, Any] | None
    latency_stats: dict[str, float | int] = Field(default_factory=dict)
    ingestion: dict[str, Any] = Field(default_factory=dict)
