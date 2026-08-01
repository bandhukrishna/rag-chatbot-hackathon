# Architecture

This document describes the architecture of the RAG (Retrieval-Augmented
Generation) Chatbot.

## Overview

The system answers questions about a local corpus of PDF documents. It
extracts and chunks the text, embeds it into a vector index (FAISS), and at
query time retrieves the most relevant chunks and uses them to ground an
answer from a local LLM (Ollama). Every answer is accompanied by its source
documents, page numbers and retrieval scores.

```mermaid
flowchart TD
    PDF[PDFs in data/pdfs] --> ING[Ingestion]
    ING --> EXT[Text Extraction]
    EXT --> OCR[OCR on scanned pages]
    OCR --> CLEAN[Cleaning / Normalization]
    CLEAN --> CHUNK[Chunking 800 tok / 20% overlap]
    CHUNK --> EMB[Embeddings bge-small-en-v1.5]
    EMB --> FAISS[FAISS Index + metadata.json]

    Q[User question] --> RETR[Retrieval]
    FAISS --> RETR
    RETR --> RERANK[Optional cross-encoder rerank]
    RETR --> LLM[Ollama qwen2.5/mistral/llama3]
    RERANK --> LLM
    LLM --> ANS[Grounded answer + citations]

    ANS --> UI[React + Vite + Tailwind UI]
    FAISS --> UI
```

## Components

### Backend (FastAPI, Python 3.11)

| Module | Responsibility |
| --- | --- |
| `app/main.py` | App factory, CORS, startup ingestion |
| `app/api/routes.py` | REST + SSE endpoints |
| `app/api/schemas.py` | Pydantic request/response models |
| `app/core/config.py` | Pydantic-settings configuration (`RAG_` prefix) |
| `app/core/logging.py` | Logging setup |
| `app/services/ingestion.py` | PDF discovery, extraction, chunking, embedding pipeline |
| `app/services/ocr.py` | Scanned-page detection + tesseract OCR |
| `app/services/text_processing.py` | Cleaning, header/footer removal, unicode normalization |
| `app/services/chunking.py` | Overlapping token-aware chunking |
| `app/services/embeddings.py` | SentenceTransformer model loading + batched embedding |
| `app/services/vector_store.py` | FAISS index wrapper + persistence |
| `app/services/retrieval.py` | Similarity search + optional reranking |
| `app/services/generation.py` | Ollama streaming generation + extractive fallback |

### Frontend (React + Vite + Tailwind CSS)

| Component | Responsibility |
| --- | --- |
| `App.jsx` | Layout, session/chat history state, SSE handling |
| `MessageBubble.jsx` | Message rendering, source chips, expandable citations |
| `RetrievalPanel.jsx` | Documents, sources, retrieved chunks with scores |
| `HealthIndicator.jsx` | Backend / embedding / LLM / OCR health |
| `Markdown.jsx` | Lightweight markdown renderer |

### Data flow

1. **Ingestion** (startup + `POST /ingest`): discover all `*.pdf` under
   `data/pdfs`, extract per-page text via PyMuPDF (falling back to pdfplumber
   then pypdf), OCR any page whose native text layer is too thin, clean and
   normalize the text, detect language, and split it into ~800-token chunks
   with 20% overlap. Chunks are embedded in batches and added to a FAISS flat
   index.
2. **Persistence**: `vector_store/faiss.index`, `vector_store/metadata.json`
   and `vector_store/index_state.json` (per-file sha1/size/mtime fingerprints)
   let the index be reloaded on startup. The index is only rebuilt when the
   source PDFs actually change; otherwise ingestion is skipped.
3. **Query**: `POST /chat` embeds the question, runs a top-k similarity search,
   optionally reranks with a cross-encoder, and streams a grounded answer from
   Ollama (qwen2.5 → mistral → llama3 preference). If no Ollama model is
   available the service returns a faithful extractive answer assembled from the
   top retrieved chunks, so the app always works without paid APIs.

## API surface

| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Health + component status |
| GET | `/documents` | List indexed documents |
| GET | `/metrics` | Index and latency metrics |
| POST | `/ingest` | Ingest / re-ingest PDFs |
| POST | `/chat` | Stream a grounded answer (SSE) |

See [API.md](API.md) for details.

## Performance notes

- Batched embedding (`embedding_batch_size=32`) and parallel per-PDF ingestion
  (up to 4 workers) keep ingestion fast on CPU.
- The FAISS index is cached on disk, so restarts do not re-embed.
- Streaming generation keeps perceived latency low; typical chat latency is
  2-5s when a local LLM is available.
