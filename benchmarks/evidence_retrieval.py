"""Offline file retrieval on reviewed evidence excerpts, never execute the indexed source."""
import argparse
import ast
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.intelligence import Candidate, rank_candidates, retrieval_metrics, terms
from app.file_importance import IndexedFile, rank_files


def corpus(rows):
    excerpts = defaultdict(dict)
    for row in rows:
        for ref in row["evidence"]:
            excerpts[ref["path"]][ref["line_start"], ref["line_end"]] = ref["content"]
    documents, edges = [], set()
    for path, parts in sorted(excerpts.items()):
        names = set()
        for snippet in parts.values():
            try:
                tree = ast.parse(snippet)
            except (SyntaxError, ValueError, RecursionError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    names.add(node.name)
                if isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    suffix = node.module.replace(".", "/") + ".py"
                    matches = [p for p in excerpts if p == suffix or p.endswith("/" + suffix)]
                    if len(matches) == 1 and matches[0] != path:
                        edges.add((path, matches[0]))
        documents.append(Candidate(path, path, " ".join(sorted(names)), "\n".join(parts[k] for k in sorted(parts))))
    return documents, sorted(edges)


def evaluate(source):
    groups = defaultdict(list)
    for line in source.read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        if row["reviewed"] and row["evidence"]:
            groups[row["repository"], row["commit_sha"]].append(row)
    scores = defaultdict(list)
    counts = defaultdict(int)
    for rows in groups.values():
        docs, edges = corpus(rows)
        if len(docs) <= 5:
            counts["excluded_small_pool"] += len(rows)
            continue
        counts["pools"] += 1
        counts["edges"] += len(edges)
        counts["files"] += len(docs)
        graph = rank_files([IndexedFile(d.path) for d in docs], edges, limit=len(docs))
        paths = [d.path for d in docs]
        for row in rows:
            q = row["instruction"]
            gold = {ref["path"] for ref in row["evidence"]}
            if any(p.casefold() in q.casefold() for p in paths):
                counts["excluded_path_in_question"] += 1
                continue
            counts["queries"] += 1
            tokens = set(terms(q))
            for mode in ("filename", "pagerank_prior", "lexical", "hybrid_graph"):
                start = time.perf_counter()
                if mode == "filename":
                    found = sorted(paths, key=lambda p: (-len(tokens.intersection(terms(Path(p).stem))), p))
                elif mode == "pagerank_prior":
                    found = [r["path"] for r in graph]
                else:
                    found = [h.id for h in rank_candidates(q, docs, edges, top_k=5,
                             mode="lexical" if mode == "lexical" else "hybrid", graph=mode != "lexical")]
                metrics = {"query_ms": 1000 * (time.perf_counter() - start)}
                for k in (3, 5):
                    m = retrieval_metrics(found, gold, k)
                    p, r = m["precision_at_k"], m["recall_at_k"]
                    metrics.update({f"precision@{k}": p, f"recall@{k}": r,
                                    f"f1@{k}": 2*p*r/(p+r) if p+r else 0})
                scores[mode].append(metrics)
    if not scores:
        raise ValueError("No eligible questions")
    return {"counts": dict(counts), "macro": {mode: {key: round(statistics.mean(r[key] for r in rows), 5)
            for key in rows[0]} for mode, rows in scores.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT/"research/dataset_final_balanced/test.jsonl")
    print(json.dumps(evaluate(parser.parse_args().data), indent=2))
