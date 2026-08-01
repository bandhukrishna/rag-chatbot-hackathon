"""Embedding service.

Loads a SentenceTransformer model with the preferred ``bge-small-en-v1.5``
and falls back to ``all-MiniLM-L6-v2`` if the preferred one cannot load.
Embeddings are computed in batches for speed.
"""

from __future__ import annotations

import threading
from typing import Any

import numpy as np

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_lock = threading.Lock()
_model = None
_model_name: str | None = None


def _normalize(vecs: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vecs / norms


def _load_model() -> tuple[Any, str]:
    global _model, _model_name
    if _model is not None and _model_name:
        return _model, _model_name

    with _lock:
        if _model is not None and _model_name:
            return _model, _model_name

        candidates = [settings.embedding_model, settings.embedding_model_fallback]
        errors = []
        for name in candidates:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model %s", name)
                model = SentenceTransformer(
                    name, device=settings.embedding_device or None
                )
                _model = model
                _model_name = name
                logger.info("Embedding model ready: %s", name)
                return _model, _model_name
            except Exception as exc:  # pragma: no cover
                errors.append(f"{name}: {exc}")
                logger.warning("Failed to load %s: %s", name, exc)
        raise RuntimeError("No embedding model could be loaded: " + " | ".join(errors))


def get_model_name() -> str:
    _, name = _load_model()
    return name


def embed_texts(texts: list[str]) -> np.ndarray:
    """Embed a list of texts (batched), returning an L2-normalized matrix."""
    if not texts:
        return np.zeros((0, _embedding_dim()), dtype=np.float32)

    model, _ = _load_model()
    batch_size = max(1, settings.embedding_batch_size)
    vecs: list[np.ndarray] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        if hasattr(model, "encode"):
            out = model.encode(
                batch,
                batch_size=batch_size,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            vecs.append(np.asarray(out, dtype=np.float32))
        else:  # pragma: no cover
            raise RuntimeError("Unsupported embedding model API")
    matrix = np.vstack(vecs) if vecs else np.zeros((0, _embedding_dim()), dtype=np.float32)
    return _normalize(matrix).astype(np.float32)


def embed_text(text: str) -> np.ndarray:
    return embed_texts([text])[0]


def _embedding_dim() -> int:
    try:
        model, _ = _load_model()
        if hasattr(model, "get_embedding_dimension"):
            return int(model.get_embedding_dimension())
        if hasattr(model, "get_sentence_embedding_dimension"):
            return int(model.get_sentence_embedding_dimension())
    except Exception:  # pragma: no cover
        pass
    return 384
