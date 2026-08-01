"""FAISS-backed vector store with local persistence and change detection."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

try:
    import faiss
except Exception as exc:  # pragma: no cover
    faiss = None
    _FAISS_IMPORT_ERROR = exc
else:
    _FAISS_IMPORT_ERROR = None


class VectorStore:
    """Thread-safe wrapper around a FAISS flat index.

    Persists the index and its metadata so the index can be reloaded on the
    next run without re-embedding everything.  A JSON "state" file records the
    source files (name, size, mtime, sha1) that produced the index so the
    index is only rebuilt when the PDFs actually change.
    """

    def __init__(self) -> None:
        self._index: Any = None
        self._metadata: list[dict] = []
        self._dim: int | None = None
        self._lock = threading.RLock()
        self._loaded: bool = False

        if faiss is None:  # pragma: no cover
            raise RuntimeError(f"faiss-cpu is required: {_FAISS_IMPORT_ERROR}")

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _ensure_dir(self) -> None:
        settings.vector_store_dir.mkdir(parents=True, exist_ok=True)

    def _metadata_path(self) -> Path:
        return settings.vector_store_dir / "metadata.json"

    def _state_path(self) -> Path:
        return settings.vector_store_dir / "index_state.json"

    def _index_path(self) -> Path:
        return settings.vector_store_dir / "faiss.index"

    def save_state(self, sources: list[dict]) -> None:
        self._ensure_dir()
        state = {"sources": sources, "count": self.count}
        self._state_path().write_text(json.dumps(state, indent=2))

    def load_state(self) -> dict | None:
        p = self._state_path()
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text())
        except Exception:
            return None

    def persist(self) -> None:
        with self._lock:
            self._ensure_dir()
            if self._index is None or self.count == 0:
                return
            faiss.write_index(self._index, str(self._index_path()))
            self._metadata_path().write_text(
                json.dumps(self._metadata, indent=2)
            )
            logger.info(
                "Persisted FAISS index (%d vectors) to %s",
                self.count,
                self._index_path(),
            )

    def load_if_present(self) -> bool:
        """Reload an existing index + metadata. Returns True on success."""
        with self._lock:
            index_path = self._index_path()
            meta_path = self._metadata_path()
            if not index_path.exists() or not meta_path.exists():
                return False
            try:
                self._index = faiss.read_index(str(index_path))
                self._metadata = json.loads(meta_path.read_text())
                self._dim = self._index.d
                if len(self._metadata) != self.count:
                    logger.warning(
                        "Metadata count (%d) != index count (%d); truncating",
                        len(self._metadata),
                        self.count,
                    )
                    self._metadata = self._metadata[: self.count]
                self._loaded = True
                logger.info(
                    "Loaded existing FAISS index with %d vectors (dim=%d)",
                    self.count,
                    self._dim,
                )
                return True
            except Exception as exc:  # pragma: no cover
                logger.warning("Could not reload index: %s", exc)
                return False

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------
    def add(self, embeddings: np.ndarray, metadata: list[dict]) -> None:
        with self._lock:
            embeddings = np.asarray(embeddings, dtype=np.float32)
            n = embeddings.shape[0]
            if n == 0:
                return
            if self._index is None:
                self._dim = int(embeddings.shape[1])
                self._index = faiss.IndexFlatIP(self._dim)
                if not faiss.get_num_gpus():  # keep things simple on CPU
                    pass
            if embeddings.shape[1] != self._dim:
                raise ValueError(
                    f"Embedding dim {embeddings.shape[1]} != index dim {self._dim}"
                )
            self._index.add(embeddings)
            self._metadata.extend(metadata)
            logger.info("Added %d vectors (total=%d)", n, self.count)

    def rebuild(self, embeddings: np.ndarray, metadata: list[dict]) -> None:
        with self._lock:
            embeddings = np.asarray(embeddings, dtype=np.float32)
            n = embeddings.shape[0]
            self._dim = int(embeddings.shape[1]) if n else self._dim
            self._index = faiss.IndexFlatIP(self._dim) if self._dim else None
            if self._index is not None and n:
                self._index.add(embeddings)
            self._metadata = list(metadata)
            logger.info("Rebuilt index with %d vectors (dim=%s)", n, self._dim)

    def clear(self) -> None:
        with self._lock:
            self._index = None
            self._metadata = []
            self._dim = None

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------
    def search(self, query_vector: np.ndarray, top_k: int) -> list[dict]:
        with self._lock:
            if self._index is None or self.count == 0:
                return []
            query = np.asarray(query_vector, dtype=np.float32).reshape(1, -1)
            k = min(top_k, self.count)
            scores, indices = self._index.search(query, k)
            results = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self._metadata):
                    continue
                meta = dict(self._metadata[int(idx)])
                results.append(
                    {
                        "score": float(score),
                        "chunk_id": meta.get("chunk_id", ""),
                        "document_id": meta.get("document_id", ""),
                        "filename": meta.get("filename", ""),
                        "page_number": meta.get("page_number"),
                        "chunk_index": meta.get("chunk_index"),
                        "text": meta.get("text", ""),
                        "metadata": meta,
                    }
                )
            return results

    @property
    def count(self) -> int:
        with self._lock:
            return int(self._index.ntotal) if self._index is not None else 0

    @property
    def is_loaded(self) -> bool:
        return self._loaded or (self._index is not None and self.count > 0)

    def documents(self) -> list[dict]:
        """List distinct documents with page ranges and chunk counts."""
        per_doc: dict[str, dict] = {}
        with self._lock:
            for m in self._metadata:
                doc_id = m.get("document_id", "")
                filename = m.get("filename", "")
                page = m.get("page_number")
                if doc_id not in per_doc:
                    per_doc[doc_id] = {
                        "document_id": doc_id,
                        "filename": filename,
                        "pages": [],
                        "chunk_count": 0,
                    }
                entry = per_doc[doc_id]
                if page not in entry["pages"]:
                    entry["pages"].append(page)
                entry["chunk_count"] += 1
        for entry in per_doc.values():
            entry["pages"].sort()
            entry["first_page"] = entry["pages"][0]
            entry["last_page"] = entry["pages"][-1]
        return list(per_doc.values())


# Singleton
vector_store = VectorStore()
