#!/usr/bin/env python3
"""Evaluate the RAG chatbot: latency, Recall@K, MRR, citation accuracy.

Usage:
    python scripts/evaluate.py --k 5 --queries data/eval/queries.json --gold data/eval/gold.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time

import httpx

BASE = "http://localhost:8000"


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


def evaluate(base, k, queries_path, gold_path) -> dict:
    queries = load_json(queries_path) or []
    gold = load_json(gold_path) or {}
    if not queries:
        return {"error": "no eval queries found (create data/eval/queries.json)"}

    results = {
        "queries": len(queries),
        "retrieval_latencies": [],
        "chat_latencies": [],
        "recall": [],
        "reciprocal_ranks": [],
        "citation_correct": 0,
        "citation_total": 0,
    }

    with httpx.Client(base_url=base, timeout=120) as client:
        for q in queries:
            qid = q.get("id")
            text = q.get("query", "")
            start = time.perf_counter()
            r = client.post("/chat", json={"message": text, "top_k": k})
            elapsed = time.perf_counter() - start
            if r.status_code != 200:
                continue
            results["chat_latencies"].append(elapsed)

            # Parse SSE to collect retrieval + answer.
            retrieved = []
            answer_parts = []
            for block in r.text.split("\n\n"):
                event = ""
                data = None
                for line in block.split("\n"):
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        try:
                            data = json.loads(line[5:].strip())
                        except Exception:
                            data = None
                if event == "meta" and data:
                    retrieved = data.get("retrieved", [])
                elif event == "token" and data:
                    answer_parts.append(data)
            answer = "".join(answer_parts)

            gold_entries = gold.get(str(qid), gold.get(qid, []))
            if not gold_entries:
                continue

            # Recall@K: gold chunk (filename,page) present in top-k.
            gold_set = {(g.get("filename"), g.get("page_number")) for g in gold_entries}
            retrieved_set = {
                (c.get("filename"), c.get("page_number")) for c in retrieved[:k]
            }
            hits = gold_set & retrieved_set
            results["recall"].append(len(hits) / max(1, len(gold_set)))

            # MRR: first gold hit position.
            rank = None
            for i, c in enumerate(retrieved, start=1):
                if (c.get("filename"), c.get("page_number")) in gold_set:
                    rank = i
                    break
            results["reciprocal_ranks"].append(1.0 / rank if rank else 0.0)

            # Citation accuracy: any cited filename appears in the answer and
            # matches a retrieved source.
            for c in retrieved:
                results["citation_total"] += 1
                if c.get("filename", "").lower() in answer.lower():
                    results["citation_correct"] += 1

    def avg(vals):
        return round(sum(vals) / len(vals), 3) if vals else None

    report = {
        "queries_evaluated": results["queries"],
        "retrieval_latency_avg": avg(results["retrieval_latencies"]),
        "chat_latency_avg": avg(results["chat_latencies"]),
        "recall_at_k": avg(results["recall"]),
        "mrr": avg(results["reciprocal_ranks"]),
        "citation_accuracy": (
            round(results["citation_correct"] / results["citation_total"], 3)
            if results["citation_total"]
            else None
        ),
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the RAG chatbot")
    parser.add_argument("--host", default=BASE)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--queries", default="data/eval/queries.json")
    parser.add_argument("--gold", default="data/eval/gold.json")
    parser.add_argument("--out", default="docs/eval_report.json")
    args = parser.parse_args()

    report = evaluate(args.host, args.k, args.queries, args.gold)
    print(json.dumps(report, indent=2))
    if "error" not in report:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2)
        print(f"Saved report to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
