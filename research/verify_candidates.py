"""Recheck the V3 queue and issue receipts only for mechanically provable labels."""
from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

from build_dataset_v1 import ROOT, SENSITIVE, blob, write_jsonl
from build_dataset_v3 import DEFAULT_QUEUE, V3, checked_license, source_inventory, source_path
from build_dataset_v2 import fingerprint
from prepare_dataset import read_rows

sys.path.insert(0, str(ROOT.parent / "backend"))
from app.erd_extractor import extract_erd_from_files
from app.static_features import extract_routes


@lru_cache(maxsize=128)
def parsed_file(source):
    return ast.parse(source)


@lru_cache(maxsize=32)
def tree_paths(directory, revision):
    return frozenset(subprocess.check_output(
        ["git", "-C", str(directory), "ls-tree", "-r", "--name-only", "-z", revision],
        timeout=45).decode("utf-8").split("\0"))


def scoped_nodes(body):
    pending = list(reversed(body))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield node
        pending.extend(reversed(list(ast.iter_child_nodes(node))))


def local_import(node, file, paths):
    if isinstance(node, ast.Import):
        modules = [(alias.name, 0) for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        modules = [(node.module, node.level)] if node.module else [(alias.name, node.level) for alias in node.names]
    else:
        return None
    matches = set()
    for module, level in modules:
        suffix = module.replace(".", "/")
        if level:
            parent = PurePosixPath(file).parent
            for _ in range(level - 1):
                parent = parent.parent
            roots = [parent / suffix]
        else:
            roots = [PurePosixPath(prefix) / suffix for prefix in ("", "src")]
        for root in roots:
            matches.update(path for path in (str(root) + ".py", str(root / "__init__.py")) if path in paths)
    return next(iter(matches)) if len(matches) == 1 else None


@lru_cache(maxsize=64)
def routes(path, source):
    return extract_routes(path, source)


def proof(row, source, paths):
    e = row["evidence"]
    path, first, last = e["path"], e["line_start"], e["line_end"]
    label = f"`{path}:{first}-{last}`"
    api = [{**r, "local_route": r.get("raw_route", r["route"])} for r in routes(path, source)
           if first <= r["line_start"] <= r["line_end"] <= last
           and r["methods"] and r.get("raw_route", r["route"]) in e["content"]
           and all(method.lower() in e["content"].casefold() for method in r["methods"])]
    if api:
        declarations = "; ".join(f"{', '.join(r['methods'])} `{r['local_route']}`" for r in api[:4])
        return ("api_declaration", f"{label} khai báo method và đường dẫn cục bộ nào?",
                f"Đoạn này khai báo {declarations} [E1]. Đây là route cục bộ tại điểm khai báo.")
    if path.endswith(".sql"):
        schema = extract_erd_from_files([SimpleNamespace(path=path, content=source)], "en")
        relations = [rel for rel in schema["relations"] if first <= rel["line_start"] <= last
                     and all(str(rel[key]) in e["content"] for key in ("from_table", "from_column", "to_table", "to_column"))]
        if relations:
            names = "; ".join(f"`{r['from_table']}.{r['from_column']}` → `{r['to_table']}.{r['to_column']}`" for r in relations[:4])
            return ("schema_relationship", f"Khóa ngoại nào có bằng chứng ở {label}?",
                    f"Quan hệ được khai báo: {names} [E1].")
        return None
    if not path.endswith(".py"):
        return None
    node = next((n for n in ast.walk(parsed_file(source))
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                 and n.name == row["symbol"] and first <= n.lineno <= last), None)
    if node is None:
        return None
    candidates = [item for item in scoped_nodes(node.body)
                  if hasattr(item, "lineno") and first <= item.lineno <= (item.end_lineno or item.lineno) <= last]
    if node.name.startswith("test_"):
        assertions = [ast.unparse(item.test) for item in candidates if isinstance(item, ast.Assert)][:2]
        if assertions and all(5 <= len(value) <= 180 for value in assertions):
            values = "; ".join(f"`{value}`" for value in assertions)
            return ("test_contract", f"Test `{node.name}` kiểm tra điều kiện nào trong {label}?",
                    f"Các assertion nhìn thấy trong đoạn trích kiểm tra {values} [E1]. "
                    "Đây là nội dung test, chưa phải kết quả thực thi.")
        return None
    for item in candidates:
        if (isinstance(item, ast.Raise) and isinstance(item.exc, ast.Call) and isinstance(item.exc.func, ast.Name)
                and item.exc.args and isinstance(item.exc.args[0], ast.Constant)
                and isinstance(item.exc.args[0].value, str) and 8 <= len(item.exc.args[0].value) <= 180):
            return ("exception_localization", f"`{node.name}` trong {label} khai báo ngoại lệ và thông báo tĩnh nào?",
                    f"`{item.exc.func.id}` với thông báo {json.dumps(item.exc.args[0].value, ensure_ascii=False)} "
                    f"được ném ở `{path}:{item.lineno}` [E1].")
        target = local_import(item, path, paths)
        if target:
            return ("dependency_edge", f"Liên kết import nội bộ tại `{path}:{item.lineno}` trỏ tới tệp nào?",
                    f"Lệnh `{ast.unparse(item)}` trong `{path}` có đích tĩnh `{target}` trong cây Git [E1].")
    if isinstance(node, ast.ClassDef):
        bases = [ast.unparse(base) for base in node.bases]
        if bases and all(first <= base.lineno <= base.end_lineno <= last and len(text) <= 80
                         for base, text in zip(node.bases, bases, strict=True)):
            return ("architecture_inheritance", f"Lớp `{node.name}` ở {label} khai báo base class nào?",
                    f"`{node.name}` khai báo kế thừa {', '.join(bases)} [E1].")
    else:
        returns = [item for item in node.body if isinstance(item, ast.Return) and item in candidates
                   and isinstance(item.value, (ast.Call, ast.BinOp, ast.Dict, ast.Compare, ast.IfExp))]
        if returns:
            result = ast.unparse(returns[-1].value)
            if 8 <= len(result) <= 120:
                return ("source_return_expression", f"Biểu thức return trực tiếp của `{node.name}` tại {label} là gì?",
                        f"Statement return ở `{path}:{returns[-1].lineno}` trả về `{result}` [E1].")
    return None


def verify(rows, inventory, *, eligible_holdouts=(), additional_train_sources=(), dispositions=None):
    stats, reasons, proofs, train_proofs, receipts = Counter(), Counter(), Counter(), Counter(), []
    seen, seen_contracts = set(), set()
    license_errors = set()
    for name, spec in inventory.items():
        try:
            checked_license(spec)
        except ValueError:
            license_errors.add(name)
    def record(reason):
        reasons[reason] += 1
        if dispositions is not None:
            dispositions[row["id"]] = reason

    for row in rows:
        stats[row["split"]] += 1
        spec = inventory.get(row["project"])
        if row["id"] in seen:
            record("duplicate_candidate_id")
            continue
        seen.add(row["id"])
        if not spec or row["project"] in license_errors:
            record("license_or_unknown_source")
            continue
        if any(row[field] != spec[key] for field, key in (("repository", "repo"), ("commit_sha", "revision"), ("split", "split"))):
            record("source_manifest_mismatch")
            continue
        e = row["evidence"]
        if (PurePosixPath(e["path"]).is_absolute() or ".." in PurePosixPath(e["path"]).parts or "\\" in e["path"]):
            record("unsafe_path")
            continue
        directory = source_path(spec)
        try:
            lines = blob(directory, spec["revision"], e["path"])
        except UnicodeDecodeError:
            lines = None
        first, last = e["line_start"], e["line_end"]
        if (not lines or not 1 <= first <= last <= len(lines)
                or "\n".join(lines[first - 1:last]) != e["content"] or fingerprint(e["content"]) != row["evidence_sha256"]):
            record("blob_range_or_hash_mismatch")
            continue
        if SENSITIVE.search(e["content"]):
            record("sensitive_pattern")
            continue
        try:
            result = proof(row, "\n".join(lines), tree_paths(directory, spec["revision"]))
        except (SyntaxError, RecursionError):
            record("source_parse_failed")
            continue
        if not result:
            record("pending_semantic_review" if e["path"].endswith(".py") else "pending_non_python_evidence")
            continue
        task, question, answer = result
        if SENSITIVE.search(answer):
            record("sensitive_pattern")
            continue
        if row["split"] != "train" and row["project"] not in eligible_holdouts:
            record("proof_verified_heldout_preserved")
            continue
        contract = re.sub(r"`[^`]*:\d+(?:-\d+)?`", "", answer).casefold()
        if contract in seen_contracts:
            record("pending_repeated_fact_pattern")
            continue
        bucket = row["project"] if row["project"] in additional_train_sources else row["split"]
        if proofs[(bucket, task)] >= 120:
            record("pending_task_balance")
            continue
        seen_contracts.add(contract)
        proofs[(bucket, task)] += 1
        if row["split"] == "train":
            train_proofs[task] += 1
        record("accepted_static_proof")
        receipts.append({"id": row["id"], "decision": "accept", "reviewer": "static-verifier-v1",
                         "rationale": f"Exact Git blob and pinned {task} proof; no runtime claim.",
                         "evidence_sha256": row["evidence_sha256"], "task_type": task,
                         "instruction": question, "answer": answer})
    return receipts, {"candidates": sum(stats.values()), "by_split": stats, "outcomes": reasons,
                      "verified_train_by_proof": train_proofs, "runtime_test_results_generated": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--receipts", type=Path, default=DEFAULT_QUEUE.with_name("v3-verified-receipts.jsonl"))
    args = parser.parse_args()
    receipts, report = verify(read_rows(args.queue), source_inventory(args.manifest))
    args.receipts.parent.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.receipts, receipts)
    V3.mkdir(exist_ok=True)
    (V3 / "verification_summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
