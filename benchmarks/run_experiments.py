"""Controlled Scientific Experiment Runner (Experiments 1-4) for AI Codebase Archaeologist.
Measures real retrieval/API/LLM metrics across repeated runs without fabricating any numbers.
"""
from __future__ import annotations
import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.intelligence import Candidate, rank_candidates, retrieval_metrics  # noqa: E402


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 4)


def run_retrieval_experiment(dataset_path: Path, k: int = 5, repeats: int = 3) -> dict:
    """Experiment 3: Compare lexical vs vector vs hybrid vs hybrid+graph (ArchaeoRAG) across repeated runs."""
    cases = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not cases:
        raise ValueError("No retrieval benchmark cases found")
    configs = [
        ("A_keyword_lexical", "lexical", False),
        ("B_vector_only", "vector", False),
        ("C_hybrid_rrf", "hybrid", False),
        ("D_archaeorag_graph", "hybrid", True),
    ]
    summary = {}
    for name, mode, use_graph in configs:
        run_metrics = []
        latencies = []
        for _ in range(repeats):
            for c in cases:
                docs = [Candidate(**x) for x in c["candidates"]]
                t0 = time.perf_counter()
                hits = rank_candidates(c["question"], docs, c.get("edges", []), top_k=k, mode=mode, graph=use_graph)
                latencies.append((time.perf_counter() - t0) * 1000.0)
                run_metrics.append(retrieval_metrics([h.id for h in hits], set(c["expected_ids"]), k))
        summary[name] = {
            "runs": repeats,
            "cases": len(cases),
            f"precision_at_{k}": round(statistics.mean(r["precision_at_k"] for r in run_metrics), 4),
            f"recall_at_{k}": round(statistics.mean(r["recall_at_k"] for r in run_metrics), 4),
            "mrr": round(statistics.mean(r["mrr"] for r in run_metrics), 4),
            "latency_p50_ms": percentile(latencies, 50),
            "latency_p95_ms": percentile(latencies, 95),
        }
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--retrieval-data", type=Path, help="Optional JSONL retrieval benchmark file for Experiment 3")
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--out", type=Path, default=Path(__file__).with_name("runs") / "experiment_summary.json")
    a = p.parse_args()

    q_rows = list(csv.DictReader(open(Path(__file__).with_name("questions.csv"), encoding="utf-8")))
    i_rows = list(csv.DictReader(open(Path(__file__).with_name("impact_cases.csv"), encoding="utf-8")))
    report = {
        "benchmark_inventory": {
            "total_questions": len(q_rows),
            "abstention_questions": sum(1 for r in q_rows if r.get("category") == "insufficient_evidence"),
            "generalization_questions": sum(1 for r in q_rows if "fastapi" in (r.get("repo_url") or "")),
            "impact_cases": len(i_rows),
        },
        "experiment_3_retrieval": run_retrieval_experiment(a.retrieval_data, a.k, a.repeats) if a.retrieval_data else "NOT_RUN (provide --retrieval-data JSONL)",
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
