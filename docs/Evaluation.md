# Evaluation

This document describes how the RAG chatbot is evaluated: metrics, scripts,
and instructions for reproducing the numbers.

## Metrics

### Latency

Two phases are measured end-to-end:

- **Retrieval latency** – time to embed the query and fetch top-k chunks.
- **Chat latency** – full round trip: retrieval + generation (streaming).
  Reported by the `done` event's `elapsed_seconds` field and aggregated in
  `GET /metrics` → `latency_stats` (samples, avg/min/max).

Target: **2–5 seconds** per chat turn when a local LLM is available.

### Recall@K

Fraction of *gold* relevant chunks (from the ground-truth set) that appear in
the top-K retrieved results:

```
Recall@K = |retrieved_top_K ∩ gold| / |gold|
```

### MRR (Mean Reciprocal Rank)

For each query, the reciprocal rank is `1 / rank` of the first gold chunk in
the retrieved list (0 if no gold chunk is retrieved). MRR is the mean over
all queries.

### Citation accuracy

Whether the source file + page number cited for a statement actually contain
supporting text. Scored as:

```
Citation accuracy = correct_citations / total_citations
```

## Ground truth

A small evaluation set lives in `data/eval/` (create it if absent):

- `queries.json` – list of `{ "id", "query", "expected_answers" }`.
- `gold.json` – map of query id → list of `{ "filename", "page_number" }`
  gold passages (chunks are matched by `filename` + `page_number`).

The evaluation script skips gracefully if the eval set is missing.

## Running evaluation

```bash
.venv/bin/python scripts/evaluate.py \
  --host http://localhost:8000 \
  --k 5 \
  --queries data/eval/queries.json \
  --gold data/eval/gold.json
```

Output (also saved to `docs/eval_report.json`):

```text
Queries:       20
Retrieval latency (avg):  0.9s
Chat latency (avg):       3.4s
Recall@5:      0.82
MRR:           0.74
Citation accuracy:        0.91
```

## Building a ground truth set

1. Pick a handful of questions per document, e.g.
   - *"What is the four-step habit loop in Atomic Habits?"*
   - *"List the seven habits in Covey's book."*
2. For each, open the source PDF and note the page(s) that contain the answer.
3. Fill `data/eval/gold.json` with `{ "filename", "page_number" }` entries.

## Interpreting results

- **Recall@K / MRR low** → chunking or embedding quality issue; try the
  reranker (`RAG_RERANK_ENABLED=true`) or a larger `top_k`.
- **Citation accuracy low** → the LLM is citing pages that do not support the
  claim; tighten the system prompt or lower `llm_temperature`.
- **Latency high** → check OCR-triggered pages, reduce `top_k`, or use a
  smaller Ollama model.
