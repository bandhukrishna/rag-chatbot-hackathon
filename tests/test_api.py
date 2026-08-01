"""API smoke tests (require a running backend on RAG_PORT, default 8000)."""

from __future__ import annotations

import os
import time
import unittest

import httpx

BASE = os.environ.get("RAG_TEST_BASE", "http://localhost:8000")


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.client = httpx.Client(base_url=BASE, timeout=60)
        # Wait for the server to be up.
        for _ in range(30):
            try:
                if self.client.get("/health").status_code == 200:
                    break
            except Exception:
                time.sleep(1)

    def tearDown(self):
        self.client.close()

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("chunks_indexed", body)

    def test_documents(self):
        r = self.client.get("/documents")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json(), list)

    def test_metrics(self):
        r = self.client.get("/metrics")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("total_chunks", body)

    def test_ingest_incremental(self):
        r = self.client.post("/ingest", json={"force": False})
        self.assertEqual(r.status_code, 200)
        self.assertIn("status", r.json())

    def test_chat_stream(self):
        r = self.client.post("/chat", json={"message": "What is atomic habits about?"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/event-stream", r.headers.get("content-type", ""))
        text = r.text
        self.assertIn("event:", text)
        self.assertIn("data:", text)


if __name__ == "__main__":
    unittest.main()
