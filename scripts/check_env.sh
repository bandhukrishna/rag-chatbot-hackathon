#!/usr/bin/env bash
# Quick environment sanity check for the RAG chatbot.
set -euo pipefail

echo "==> Python"
python3 --version
echo "==> Node / npm"
node --version && npm --version

echo "==> Python packages (venv)"
if [ -x .venv/bin/python ]; then
  .venv/bin/python - <<'PY'
import importlib
mods = ["fastapi", "uvicorn", "pydantic", "pymupdf", "pdfplumber", "pypdf",
        "sentence_transformers", "faiss", "numpy", "langdetect"]
for m in mods:
    try:
        mod = importlib.import_module(m)
        print(f"  [ok] {m}")
    except Exception as exc:
        print(f"  [!!] {m}: {exc}")
PY
else
  echo "  [!!] .venv missing - run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
fi

echo "==> OCR tooling"
for b in tesseract pdftoppm; do
  if command -v "$b" >/dev/null; then echo "  [ok] $b"; else echo "  [!!] $b missing"; fi
done

echo "==> Ollama"
if command -v ollama >/dev/null; then
  echo "  [ok] $(ollama --version 2>/dev/null || echo installed)"
  ollama list 2>/dev/null || true
else
  echo "  [!!] ollama not found (optional; the app falls back to extractive answers)"
fi

echo "==> PDFs"
find data/pdfs -name '*.pdf' -type f 2>/dev/null | wc -l | sed 's/^/  count: /'

echo "==> Done"
