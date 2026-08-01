#!/usr/bin/env python3
"""CLI to ingest PDFs into the vector store.

Usage:
    python scripts/ingest.py                 # incremental ingest
    python scripts/ingest.py --force         # full rebuild
    python scripts/ingest.py --status        # print index status
"""

from __future__ import annotations

import argparse
import json
import sys

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.logging import setup_logging
from app.services import ingestion
from app.services.vector_store import vector_store

setup_logging()


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest PDFs into the RAG vector store")
    parser.add_argument("--force", action="store_true", help="Rebuild the full index")
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print current index status and exit",
    )
    args = parser.parse_args()

    if args.status:
        docs = vector_store.documents()
        state = vector_store.load_state()
        print(
            json.dumps(
                {
                    "documents": docs,
                    "total_chunks": vector_store.count,
                    "index_loaded": vector_store.is_loaded,
                    "state": state,
                },
                indent=2,
                default=str,
            )
        )
        return 0

    files = ingestion.discover_pdfs()
    print(f"Discovered {len(files)} PDF(s):")
    for f in files:
        print(f"  - {f.name}")

    result = ingestion.ingest_all(files, force=args.force)
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
