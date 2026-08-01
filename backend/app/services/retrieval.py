"""Retrieval service: hybrid (dense + lexical) search over the FAISS index."""

from __future__ import annotations

import re
import threading

from app.core.config import settings
from app.core.logging import get_logger
from app.services import embeddings
from app.services.vector_store import vector_store

logger = get_logger(__name__)

_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "what", "which",
    "who", "whom", "when", "where", "why", "how", "is", "are", "was", "were",
    "be", "been", "being", "do", "does", "did", "have", "has", "had", "this",
    "that", "these", "those", "of", "in", "on", "at", "to", "for", "with",
    "from", "by", "about", "into", "can", "could", "will", "would", "should",
    "your", "you", "i", "we", "they", "he", "she", "it", "its", "them", "me",
}

# Weights for the hybrid score: dense similarity + lexical overlap.
_DENSE_WEIGHT = 0.68
_LEX_WEIGHT = 0.32

# Front-matter / promo text that should never rank as an answer.
_FRONT_MATTER_PATTERNS = [
    re.compile(r"praise for", re.IGNORECASE),
    re.compile(r"also by\b", re.IGNORECASE),
    re.compile(r"all rights reserved", re.IGNORECASE),
    re.compile(r"copyright", re.IGNORECASE),
    re.compile(r"^isbn", re.IGNORECASE),
    re.compile(r"published by", re.IGNORECASE),
    re.compile(r"^contents\b", re.IGNORECASE),
    re.compile(r"foreword to the", re.IGNORECASE),
    re.compile(r"^a covey family tribute", re.IGNORECASE),
]

_FRONT_MATTER_PENALTY = 0.8

_reranker = None
_reranker_lock = threading.Lock()
_reranker_attempted = False


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']{3,}", (text or "").lower()) if w not in _STOPWORDS}


def _lexical_score(query_tokens: set[str], doc_tokens: set[str]) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    return len(query_tokens & doc_tokens) / len(query_tokens)


def _get_reranker():
    """Lazily load the cross-encoder reranker (optional)."""
    global _reranker, _reranker_attempted
    if _reranker_attempted or not settings.rerank_enabled:
        return _reranker
    with _reranker_lock:
        if _reranker_attempted:
            return _reranker
        _reranker_attempted = True
        try:
            from sentence_transformers import CrossEncoder

            logger.info("Loading reranker %s", settings.reranker_model)
            _reranker = CrossEncoder(settings.reranker_model, device="cpu")
        except Exception as exc:  # pragma: no cover
            logger.warning("Reranker unavailable: %s", exc)
            _reranker = None
    return _reranker


def _dedupe(results: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for r in results:
        key = r["chunk_id"]
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def _mmr_select(
    candidates: list[dict],
    query_tokens: set[str],
    k: int,
    lambda_: float = 0.72,
) -> list[dict]:
    """Diversity-aware selection (Maximal Marginal Relevance).

    Keeps highly relevant chunks while avoiding near-duplicates (e.g. several
    front-matter pages that all quote the book title).
    """
    for c in candidates:
        c["_toks"] = _tokenize(c["text"])

    selected: list[dict] = []
    remaining = list(candidates)
    while len(selected) < k and remaining:
        best, best_val = None, float("-inf")
        for c in remaining:
            relevance = c["hybrid_score"]
            max_sim = (
                max(_jaccard(c["_toks"], s["_toks"]) for s in selected)
                if selected
                else 0.0
            )
            mmr = lambda_ * relevance - (1 - lambda_) * max_sim
            if mmr > best_val:
                best, best_val = c, mmr
        selected.append(best)
        remaining.remove(best)

    for c in candidates:
        c.pop("_toks", None)
    return selected


def _is_front_matter(text: str) -> bool:
    head = (text or "")[:300]
    return any(p.search(head) for p in _FRONT_MATTER_PATTERNS)


def _contains_query_ngram(query: str, text: str, n: int = 4) -> bool:
    """True if the chunk text contains a run of n consecutive query tokens."""
    q = re.findall(r"[a-z0-9']+", (query or "").lower())
    t = re.findall(r"[a-z0-9']+", (text or "").lower())
    if len(q) < n:
        return False
    ngrams = set(zip(*(t[i:] for i in range(n))))
    return any(tuple(q[i : i + n]) in ngrams for i in range(len(q) - n + 1))


def retrieve(query: str, top_k: int | None = None, threshold: float | None = None) -> list[dict]:
    """Hybrid retrieval: dense search + lexical boost, optional rerank."""
    k = top_k or settings.top_k
    threshold = threshold if threshold is not None else settings.similarity_threshold

    if vector_store.count == 0:
        return []

    query_vector = embeddings.embed_text(query)
    candidates = vector_store.search(query_vector, top_k=max(k * 8, 32))

    if not candidates:
        return []

    query_tokens = _tokenize(query)

    # Hybrid scoring: keep dense as a floor, rank by combined signal.
    for c in candidates:
        doc_tokens = _tokenize(c["text"])
        lex = _lexical_score(query_tokens, doc_tokens)
        dense = c["score"]
        c["dense_score"] = dense
        c["lexical_score"] = lex
        c["hybrid_score"] = _DENSE_WEIGHT * dense + _LEX_WEIGHT * lex
        if _is_front_matter(c["text"]):
            c["hybrid_score"] *= _FRONT_MATTER_PENALTY
        if _contains_query_ngram(query, c["text"]):
            c["hybrid_score"] *= 0.55
        if c.get("page_number") == 1:
            c["hybrid_score"] *= 0.7

    candidates = [c for c in candidates if c["dense_score"] >= 0.35]
    candidates.sort(key=lambda c: c["hybrid_score"], reverse=True)
    candidates = _dedupe(candidates)
    # Diversity-aware selection over the top candidates.
    candidates = _mmr_select(candidates[:16], query_tokens, k=max(k, 3))

    reranker = _get_reranker()
    if reranker is not None and candidates:
        try:
            pairs = [(query, c["text"]) for c in candidates]
            scores = reranker.predict(pairs)
            for c, s in zip(candidates, scores):
                c["rerank_score"] = float(s)
            candidates.sort(key=lambda c: c["rerank_score"], reverse=True)
        except Exception as exc:  # pragma: no cover
            logger.warning("Rerank step failed: %s", exc)

    # Keep results whose combined relevance clears the threshold.
    ranked = []
    for c in candidates:
        score = c.get("rerank_score", c["hybrid_score"])
        c["score"] = float(score)
        c.setdefault("rerank_score", None)
        if score >= threshold:
            ranked.append(c)
        if len(ranked) >= k:
            break
    return ranked
