"""Benchmark the semantic cache against a running backend.

Clears the cache, asks each question twice (first a miss, then a hit), then
asks paraphrased versions, and prints hit/miss and latency for every request
plus the average speedup of a hit over a miss.

Every request is a new conversation, so the first-message precheck applies.
A miss runs the full pipeline (about 3 LLM calls); a hit runs none (a
paraphrase that misses the raw precheck still costs one refine call).

Usage (backend running with ENABLE_KB_MANAGER=true, for DELETE /cache):
    python -m scripts.cache_benchmark
    python -m scripts.cache_benchmark --base-url http://localhost:8000
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

QUESTIONS = [
    "How much sleep should an adult get?",
    "How many days a week should I do strength training?",
    "Why is protein important?",
    "What are healthy fats?",
    "Is walking considered exercise?",
]

PARAPHRASES = [
    "how much sleep does an adult need each night",
    "why is protein so important?",
    "Does walking count as exercise?",
]


def _request(base_url: str, method: str, path: str, body: dict | None = None, timeout: float = 120) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base_url + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "X-User-Id": BENCH_USER},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read() or b"{}")


BENCH_USER = str(uuid.uuid4())


def ask(base_url: str, question: str) -> dict:
    started = time.perf_counter()
    body = _request(base_url, "POST", "/chat", {"message": question})
    latency_ms = (time.perf_counter() - started) * 1000
    return {
        "question": question,
        "cached": bool(body.get("cached")),
        "similarity": body.get("cache_similarity"),
        "answered_by": body.get("answered_by"),
        "escalated": body.get("escalated"),
        "latency_ms": latency_ms,
    }


def _print_table(rows: list[tuple[str, dict]]) -> None:
    width = max(len(r["question"]) for _, r in rows)
    header = f"{'phase':<10} {'question':<{width}}  {'result':<6} {'match':>6} {'source':<6} {'latency_ms':>10}"
    print(header)
    print("-" * len(header))
    for phase, r in rows:
        match = f"{r['similarity'] * 100:.0f}%" if r["similarity"] is not None else "-"
        print(
            f"{phase:<10} {r['question']:<{width}}  {'hit' if r['cached'] else 'miss':<6} "
            f"{match:>6} {r['answered_by'] or '-':<6} {r['latency_ms']:>10.0f}"
        )


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    try:
        cleared = _request(base, "DELETE", "/cache")["cleared"]
    except urllib.error.HTTPError as e:
        sys.exit(f"DELETE /cache failed ({e.code}); start the backend with ENABLE_KB_MANAGER=true.")
    except urllib.error.URLError as e:
        sys.exit(f"Backend not reachable at {base}: {e.reason}")
    print(f"Cleared {cleared} cache entr(ies).\n")

    rows: list[tuple[str, dict]] = []
    try:
        for q in QUESTIONS:
            rows.append(("first", ask(base, q)))
            rows.append(("repeat", ask(base, q)))
        for q in PARAPHRASES:
            rows.append(("paraphrase", ask(base, q)))
    except urllib.error.HTTPError as e:
        _print_table(rows) if rows else None
        sys.exit(f"\n/chat failed with HTTP {e.code} (LLM quota or backend error); stopping.")

    _print_table(rows)

    misses = [r["latency_ms"] for _, r in rows if not r["cached"]]
    hits = [r["latency_ms"] for _, r in rows if r["cached"]]
    repeat_pairs = [
        (rows[i][1]["latency_ms"], rows[i + 1][1]["latency_ms"])
        for i in range(0, 2 * len(QUESTIONS), 2)
        if not rows[i][1]["cached"] and rows[i + 1][1]["cached"]
    ]
    para_hits = sum(1 for phase, r in rows if phase == "paraphrase" and r["cached"])

    print()
    print(f"Hits: {len(hits)}/{len(rows)}  (paraphrases: {para_hits}/{len(PARAPHRASES)})")
    avg_miss, avg_hit = _avg(misses), _avg(hits)
    if avg_miss is not None:
        print(f"Average miss latency: {avg_miss:.0f} ms")
    if avg_hit is not None:
        print(f"Average hit latency:  {avg_hit:.0f} ms")
    if avg_miss and avg_hit:
        print(f"Average speedup (all hits vs all misses): {avg_miss / avg_hit:.1f}x")
    if repeat_pairs:
        speedups = [miss / hit for miss, hit in repeat_pairs if hit > 0]
        print(f"Average speedup (same question, miss -> hit): {_avg(speedups):.1f}x over {len(speedups)} pair(s)")


if __name__ == "__main__":
    main()
