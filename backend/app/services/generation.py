"""Generation service: grounded answer synthesis from retrieved chunks.

Primary provider is Ollama (preference: qwen2.5, mistral, llama3).  When no
Ollama endpoint or model is available the service falls back to a
deterministic, faithful extractive answer built from the retrieved chunks so
the application always remains functional (no paid APIs are ever required).
"""

from __future__ import annotations

import json
import re
import threading
from typing import Iterator

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_lock = threading.Lock()
_ollama_models: list[str] | None = None


def _sanitize(text: str) -> str:
    return (text or "").strip()


def _ollama_base() -> str:
    return settings.ollama_base_url.rstrip("/")


def detect_ollama_models() -> list[str]:
    """Return models Ollama currently has pulled, or [] if unreachable."""
    global _ollama_models
    if _ollama_models is not None:
        return _ollama_models
    with _lock:
        if _ollama_models is not None:
            return _ollama_models
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{_ollama_base()}/api/tags")
                if resp.status_code == 200:
                    data = resp.json()
                    models = sorted(
                        {m.get("name", "") for m in data.get("models", []) if m.get("name")}
                    )
                    _ollama_models = models
                    logger.info("Ollama models available: %s", _ollama_models)
                    return _ollama_models
        except Exception as exc:
            logger.info("Ollama not reachable at %s: %s", _ollama_base(), exc)
        _ollama_models = []
        return _ollama_models


def _size_rank(model_name: str) -> float:
    """Rank model tags like qwen2.5:1.5b by parameter size (smaller = faster on CPU)."""
    tag = model_name.split(":")[1] if ":" in model_name else "latest"
    m = re.search(r"([\d.]+)b", tag.lower())
    if m:
        return float(m.group(1))
    return 999.0


def pick_ollama_model() -> str | None:
    """Choose the best available Ollama model per preference order.

    Within a preferred family the smallest tag wins, which keeps generation
    responsive on CPU-only machines (larger models time out).
    """
    available = detect_ollama_models()
    if not available:
        return None
    for preferred in settings.llm_preference:
        candidates = [m for m in available if m.split(":")[0] == preferred]
        if candidates:
            candidates.sort(key=_size_rank)
            return candidates[0]
    # Fall back to the smallest available.
    return sorted(available, key=_size_rank)[0]


def ollama_generate_stream(
    prompt: str,
    *,
    system: str,
    model: str,
) -> Iterator[str]:
    """Stream tokens from Ollama's chat endpoint."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "stream": True,
        "options": {
            "temperature": settings.llm_temperature,
            "num_predict": settings.llm_max_tokens,
            "repeat_penalty": 1.4,
            "repeat_last_n": 64,
            "num_ctx": 8192,
        },
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(settings.ollama_timeout_seconds)) as client:
            with client.stream(
                "POST",
                f"{_ollama_base()}/api/chat",
                json=payload,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("done"):
                        break
                    delta = chunk.get("message", {}).get("content", "")
                    if delta:
                        yield delta
    except Exception as exc:
        logger.warning("Ollama stream error: %s", exc)
        raise


def extractive_answer(retrieved: list[dict], query: str) -> str:
    """Faithful fallback answer assembled from retrieved chunks."""
    if not retrieved:
        return (
            "I could not find enough relevant evidence in the ingested documents to "
            "answer this question confidently."
        )
    top = retrieved[0]["text"]
    # Pick a representative sentence that seems to answer the query.
    sentences = re.split(r"(?<=[.!?])\s+", top)
    answer_sentences: list[str] = []
    query_terms = {w.lower() for w in re.findall(r"\w+", query) if len(w) > 2}
    for s in sentences:
        s_terms = {w.lower() for w in re.findall(r"\w+", s)}
        if query_terms and s_terms & query_terms:
            answer_sentences.append(s)
    if not answer_sentences:
        answer_sentences = sentences[:3]
    snippet = " ".join(answer_sentences[:4]).strip()
    intro = (
        "Note: no local LLM (Ollama) is currently available, so this answer was "
        "assembled directly from the retrieved source text.\n\n"
    )
    return intro + snippet


class GenerationService:
    """Facade that routes generation to Ollama or the extractive fallback."""

    def __init__(self) -> None:
        self._model: str | None = None
        self._probed = False

    @property
    def provider(self) -> str:
        self._ensure_probe()
        return "ollama" if self._model else "extractive"

    @property
    def model(self) -> str | None:
        self._ensure_probe()
        return self._model

    def _ensure_probe(self) -> None:
        if self._probed:
            return
        self._model = pick_ollama_model()
        self._probed = True
        logger.info("Generation provider: %s (model=%s)", self.provider, self.model)

    def _system_prompt(self) -> str:
        return (
            "You are a precise research assistant. Answer the user's question "
            "using ONLY the context passages provided below. The context DOES "
            "contain enough information to answer the question. Extract the "
            "relevant facts and restate them concisely in 3-8 sentences. Cite "
            "the source file and page number for each claim, e.g. "
            "\"(Atomic habits.pdf, p.45)\". Never say the context is "
            "insufficient unless it truly lacks any relevant facts. Do not "
            "repeat the same sentence twice and do not invent facts."
        )

    def _build_prompt(self, query: str, retrieved: list[dict]) -> str:
        context_parts = []
        for i, r in enumerate(retrieved, 1):
            context_parts.append(
                f"[{i}] Source: {r['filename']}, page {r['page_number']}\n{r['text']}"
            )
        context = "\n\n".join(context_parts)
        return (
            f"CONTEXT:\n{context}\n\n"
            f"QUESTION:\n{query}\n\n"
            "ANSWER (with citations):"
        )

    def stream_answer(self, query: str, retrieved: list[dict]) -> Iterator[str]:
        """Yield answer text tokens (LLM stream or extractive fallback)."""
        self._ensure_probe()
        if not self._model or not retrieved:
            if not retrieved:
                yield (
                    "I could not find enough relevant evidence in the ingested "
                    "documents to answer this question confidently."
                )
            else:
                yield extractive_answer(retrieved, query)
            return
        try:
            yield from ollama_generate_stream(
                self._build_prompt(query, retrieved),
                system=self._system_prompt(),
                model=self._model,
            )
        except Exception as exc:
            logger.warning("LLM failed, using extractive fallback: %s", exc)
            yield extractive_answer(retrieved, query)


generation_service = GenerationService()
