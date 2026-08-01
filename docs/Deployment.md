# Deployment

This guide covers running the RAG chatbot locally, in a container, or on a
server. The system is designed to run entirely on CPU with local tools (no
paid APIs required).

## Prerequisites

- Python 3.11+
- Node.js 18+ / npm
- 4 GB+ RAM (more if you use OCR-heavy PDFs)
- Optional: [Ollama](https://ollama.com) for LLM-powered answers, plus
  `poppler-utils` and `tesseract-ocr` for OCR.

## Local deployment

```bash
# 1. Install backend dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. (Optional) Install system OCR tooling
sudo apt-get install -y poppler-utils tesseract-ocr
#   (macOS: brew install poppler tesseract)

# 3. (Optional) Install Ollama and pull a preferred model
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5

# 4. Install frontend dependencies
cd frontend && npm install && cd ..

# 5. Configure environment (optional)
cp .env.example .env

# 6. Start everything
./scripts/start.sh
# backend  -> http://localhost:8000  (docs at /docs)
# frontend -> http://localhost:5173
```

Alternatively start services separately:

```bash
# Backend
cd backend && ../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# Frontend
cd frontend && npm run dev -- --port 5173
```

## Configuration

All configuration is via environment variables with the `RAG_` prefix (see
`.env.example`). Key variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `RAG_DATA_DIR` | `./data/pdfs` | PDF source directory |
| `RAG_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Embedding model |
| `RAG_EMBEDDING_MODEL_FALLBACK` | `sentence-transformers/all-MiniLM-L6-v2` | Fallback model |
| `RAG_CHUNK_TOKENS` | `800` | Chunk size (tokens) |
| `RAG_CHUNK_OVERLAP_RATIO` | `0.2` | Overlap ratio |
| `RAG_TOP_K` | `5` | Retrieved chunks per query |
| `RAG_OCR_ENABLED` | `true` | Enable scanned-page OCR |
| `RAG_OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint |
| `RAG_LLM_PREFERENCE` | `qwen2.5,mistral,llama3` | Model preference order |
| `RAG_LLM_PROVIDER` | `ollama` | `ollama` (falls back automatically) |

## Docker (optional)

The project includes no container by default (a hackathon focus on a working
local app). A suggested container setup:

```dockerfile
FROM python:3.11-slim
RUN apt-get update && apt-get install -y poppler-utils tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["bash", "scripts/start.sh"]
```

## Adding new PDFs

Drop any `.pdf` file into `data/pdfs/` and either restart the backend or call:

```bash
curl -X POST http://localhost:8000/ingest
```

Ingestion is incremental: unchanged files are skipped via sha1 fingerprints.

## Production notes

- Run the backend behind a reverse proxy with TLS.
- Set a restrictive `RAG_CORS_ORIGINS` list in production.
- Use a multi-worker `uvicorn --workers N` for concurrency; the FAISS index is
  thread-safe, but embedding model loading is lazy and shared per process.
- Persist `vector_store/` if you want the index to survive redeploys.
