# API Reference

Base URL: `http://localhost:8000` (the frontend proxies `/api` to this).

All responses are JSON unless noted. Streaming chat uses
[Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events).

Interactive OpenAPI docs: `GET http://localhost:8000/docs`.

---

## GET `/`

Service banner with links to the main endpoints.

## GET `/health`

Component health and status.

```json
{
  "status": "ok",
  "documents_indexed": 10,
  "chunks_indexed": 1234,
  "embedding_model": "BAAI/bge-small-en-v1.5",
  "llm_provider": "ollama",
  "llm_model": "qwen2.5",
  "vector_store_loaded": true,
  "ocr_available": true,
  "version": "1.0.0"
}
```

## GET `/documents`

List of indexed documents with page ranges and chunk counts.

```json
[
  {
    "document_id": "ab12cd34ef56",
    "filename": "Atomic habits.pdf",
    "first_page": 1,
    "last_page": 320,
    "pages": [1, 2, 3],
    "chunk_count": 450
  }
]
```

## GET `/metrics`

Index statistics, latency stats and ingestion info.

```json
{
  "documents": [],
  "total_chunks": 1234,
  "total_documents": 10,
  "index_state": { "sources": [] },
  "latency_stats": { "samples": 12, "avg_seconds": 3.1 },
  "ingestion": { "data_dir": "./data/pdfs", "pdf_files_found": 10 }
}
```

## POST `/ingest`

Trigger ingestion. Incremental by default (only changed PDFs are re-embedded).

Body (optional):

```json
{ "force": false }
```

`force: true` rebuilds the whole index from scratch.

Response:

```json
{
  "reports": [
    { "filename": "Atomic habits.pdf", "document_id": "ab12cd34ef56",
      "pages": 320, "chunks": 450, "ocr_pages": 0, "language": "en" }
  ],
  "skipped": 9,
  "status": "ok",
  "total_chunks": 1234,
  "elapsed_seconds": 12.4
}
```

## POST `/chat`

Streams a grounded answer as Server-Sent Events.

Request:

```json
{
  "message": "What is a habit loop?",
  "history": [
    { "role": "user", "content": "Tell me about habits" },
    { "role": "assistant", "content": "Habits are..." }
  ],
  "top_k": 5,
  "similarity_threshold": 0.0
}
```

SSE events:

1. **`meta`** – retrieval panel data:

   ```json
   {
     "retrieved": [
       { "chunk_id": "…", "document_id": "…", "filename": "Atomic habits.pdf",
         "page_number": 45, "score": 0.62, "text": "…" }
     ],
     "citations": [ { "chunk_id": "…", "filename": "…", "page_number": 45,
                      "score": 0.62, "text": "…" } ],
     "sources": [ { "filename": "Atomic habits.pdf", "pages": [45, 47] } ]
   }
   ```

2. **`token`** – one chunk of generated answer text (many events).

3. **`done`** – final event:

   ```json
   { "elapsed_seconds": 3.2, "citation_count": 5 }
   ```

If no relevant chunks are found, the stream emits a `meta` event with empty
retrieval plus a single `answer` event explaining that evidence is
insufficient.

---

## Error handling

| Status | Meaning |
| --- | --- |
| 400 | Invalid request (e.g. empty `message`) |
| 404 | Unknown route |
| 500 | Internal error (logged server-side) |

## Streaming example (curl)

```bash
curl -N -X POST http://localhost:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"What is atomic habits about?"}'
```
