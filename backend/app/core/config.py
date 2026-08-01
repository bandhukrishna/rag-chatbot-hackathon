"""Central configuration for the RAG chatbot.

Settings are loaded from environment variables (prefix ``RAG_``) and
fall back to sensible defaults suitable for a hackathon deployment.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RAG_",
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Paths -------------------------------------------------------------
    data_dir: Path = Field(default=BASE_DIR / "data" / "pdfs")
    vector_store_dir: Path = Field(default=BASE_DIR / "vector_store")
    index_file: Path = Field(default=BASE_DIR / "vector_store" / "faiss.index")
    metadata_file: Path = Field(default=BASE_DIR / "vector_store" / "metadata.json")
    index_state_file: Path = Field(default=BASE_DIR / "vector_store" / "index_state.json")

    # --- Embeddings --------------------------------------------------------
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_model_fallback: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_batch_size: int = 32
    embedding_device: str = "cpu"

    # --- Chunking ----------------------------------------------------------
    chunk_tokens: int = 800
    chunk_overlap_ratio: float = 0.2

    # --- Retrieval ---------------------------------------------------------
    top_k: int = 5
    similarity_threshold: float = 0.45
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_enabled: bool = False
    rerank_top_k: int = 5

    # --- OCR ---------------------------------------------------------------
    ocr_enabled: bool = True
    ocr_lang: str = "eng"
    ocr_min_text_chars: int = 40
    ocr_dpi: int = 200

    # --- Generation / LLM --------------------------------------------------
    llm_provider: str = "ollama"  # "ollama" | "mock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_timeout_seconds: float = 90.0
    llm_preference: list[str] = ["qwen2.5", "mistral", "llama3"]
    llm_max_tokens: int = 300
    llm_temperature: float = 0.1

    # --- Server ------------------------------------------------------------
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = ["*"]

    # --- Behaviour ---------------------------------------------------------
    auto_ingest_on_startup: bool = True
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
