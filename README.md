# RAG Chatbot

A **production-ready Retrieval-Augmented Generation (RAG) chatbot** that
answers questions grounded in a local PDF library. It extracts, chunks and
embeds every PDF under `data/pdfs/` into a FAISS vector index, then retrieves
the most relevant passages and streams a cited answer from a local LLM
(Ollama) — with zero reliance on paid APIs.

![stack](https://img.shields.io/badge/FastAPI-2.0-blue)
![stack](https://img.shields.io/badge/React%2018-dark)
![stack](https://img.shields.io/badge/FAISS-1.8-orange)

---

## Screenshots

> TODO: add screenshots of the chat UI here.

```
[Screenshot placeholder: chat window with dark theme, streaming answer,
 source chips and the retrieval panel on the right.]
```

---

## Features

- **Automatic PDF ingestion** — discovers every `.pdf` in `data/pdfs/` (no
  hard-coded filenames); drop in more PDFs and they are ingested automatically.
- **Smart OCR** — detects scanned/image-only pages and runs tesseract only
  when needed.
- **Robust text extraction** — PyMuPDF → pdfplumber → pypdf fallback chain,
  header/footer removal, whitespace + unicode normalization, language
  detection.
- **Token-aware chunking** — ~800-token chunks with 20% overlap and rich
  metadata (filename, page_number, chunk_id, document_id).
- **Local embeddings** — `BAAI/bge-small-en-v1.5` (fallback:
  `all-MiniLM-L6-v2`), batched for speed.
- **FAISS vector store** — persisted locally, auto-reloaded on startup,
  rebuilt only when source PDFs change (sha1 fingerprints).
- **Grounded generation** — Ollama (qwen2.5 → mistral → llama3 preference)
  with a deterministic extractive fallback when no LLM is available.
- **Every answer shows** — the final answer, source PDF names, page numbers,
  retrieved chunks and similarity scores. Insufficient evidence is explicitly
  stated.
- **Modern dark chat UI** — React + Vite + Tailwind, streaming answers, chat
  history, retrieval panel, citation panel, health indicator.

## Architecture

```
backend/            FastAPI application (ingestion, retrieval, generation)
frontend/           React + Vite + Tailwind chat UI
data/pdfs/          PDF corpus (auto-discovered)
vector_store/       FAISS index + metadata + state (auto-generated)
scripts/            start.sh, ingest.py, evaluate.py, check_env.sh
tests/              unit + API smoke tests
docs/               Architecture, API, Deployment, Evaluation
```

```
PDFs ──► Extraction ──► OCR (scanned pages) ──► Cleaning ──► Chunking
   ──► Embeddings ──► FAISS index (persisted)

Question ──► Top-k retrieval ──► (rerank) ──► Ollama ──► Cited answer ──► UI
```

Full details: [docs/Architecture.md](docs/Architecture.md).

## Quick start

### 1. Install dependencies

```bash
# Backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# OCR tooling (optional but recommended)
sudo apt-get install -y poppler-utils tesseract-ocr

# Frontend
cd frontend && npm install && cd ..

# Local LLM (optional; falls back to extractive answers otherwise)
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5
```

### 2. Configure

```bash
cp .env.example .env   # optional; sensible defaults are already set
```

### 3. Run

```bash
./scripts/start.sh
```

- Frontend: http://localhost:5173
- Backend API: http://localhost:8000 (Swagger at `/docs`)
- Health: `curl http://localhost:8000/health`

On startup the backend ingests all PDFs, builds/loads the FAISS index, and is
ready to chat. To (re)ingest manually:

```bash
curl -X POST http://localhost:8000/ingest          # incremental
curl -X POST http://localhost:8000/ingest -d '{"force":true}' -H 'Content-Type: application/json'  # full rebuild
```

## Running separately

```bash
# Backend
cd backend && ../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# Frontend
cd frontend && npm run dev -- --port 5173
```

## Folder structure

```
.
├── backend/
│   └── app/
│       ├── api/            # routes + schemas
│       ├── core/           # config + logging
│       ├── services/       # ingestion, ocr, text, chunking, embeddings,
│       │                   # vector_store, retrieval, generation
│       ├── utils/          # shared helpers
│       └── main.py         # FastAPI entrypoint
├── data/
│   └── pdfs/               # PDF corpus (add files here)
├── docs/                   # Architecture, API, Deployment, Evaluation
├── frontend/               # React + Vite + Tailwind UI
├── scripts/                # start.sh, ingest.py, evaluate.py, check_env.sh
├── tests/                  # test_text_processing, test_chunking, test_api
├── vector_store/           # generated FAISS index + metadata
├── .env.example
├── README.md
└── requirements.txt
```

## Configuration

All settings use the `RAG_` prefix and are documented in `.env.example` and
[docs/Deployment.md](docs/Deployment.md). Highlights:

| Variable | Default |
| --- | --- |
| `RAG_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` |
| `RAG_CHUNK_TOKENS` | `800` |
| `RAG_CHUNK_OVERLAP_RATIO` | `0.2` |
| `RAG_TOP_K` | `5` |
| `RAG_OCR_ENABLED` | `true` |
| `RAG_OLLAMA_BASE_URL` | `http://localhost:11434` |
| `RAG_LLM_PREFERENCE` | `qwen2.5,mistral,llama3` |

## API

| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Health + component status |
| GET | `/documents` | List indexed documents |
| GET | `/metrics` | Index + latency metrics |
| POST | `/ingest` | Ingest / re-ingest PDFs |
| POST | `/chat` | Stream a cited answer (SSE) |

See [docs/API.md](docs/API.md).

## Testing & evaluation

```bash
# Unit tests
.venv/bin/python -m pytest tests/ -q

# API smoke tests (backend running)
RAG_TEST_BASE=http://localhost:8000 .venv/bin/python -m pytest tests/test_api.py -q

# Evaluation: latency, Recall@K, MRR, citation accuracy
.venv/bin/python scripts/evaluate.py --k 5
```

See [docs/Evaluation.md](docs/Evaluation.md).

## Performance

- **Target**: 2–5 second chat responses where practical (CPU-local LLMs are
  the main variable; the extractive fallback is near-instant).
- Parallel per-PDF ingestion, batched embeddings, cached on-disk FAISS index.

## Future improvements

- [ ] Add a cross-encoder reranker (`RAG_RERANK_ENABLED=true`) for better
      retrieval quality.
- [ ] Hybrid search: BM25 (lexical) + dense embeddings.
- [ ] Multi-modal RAG (embedding tables/figures).
- [ ] Docker/Compose packaging + CI.
- [ ] Persistent chat history on the backend.
- [ ] Query expansion and self-consistency checks for the LLM.
- [ ] Ingestion status events streamed to the UI.

## License

Hackathon project. Third-party models and datasets retain their own licenses.
