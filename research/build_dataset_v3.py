"""Collect pinned source candidates and promote reviewed references."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
from collections import Counter, deque
from pathlib import Path, PurePosixPath

from build_dataset_v1 import ROOT, SENSITIVE, blob, evidence_at, write_jsonl
from build_dataset_v2 import SOURCES, SPLITS, add, check_near_duplicates, fingerprint, make_row
from prepare_dataset import read_rows, validate_partition

V2 = ROOT / "dataset_v2"
V3 = ROOT / "dataset_v3"
DEFAULT_QUEUE = ROOT / "collection_runs/v3-candidates.jsonl"
SUFFIXES = {".py", ".go", ".js", ".ts", ".tsx", ".sql", ".rs", ".java", ".cs"}
DECLARATION = re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:func(?:tion)?|class|interface|CREATE TABLE)\s+[\w.(]", re.I)
SKIP = {".github", "vendor", "node_modules", "dist", "fixtures", "third_party"}
LICENSE_MARKERS = {"MIT": "permission is hereby granted", "Apache-2.0": "apache license",
                   "BSD-3-Clause": "redistribution and use", "BSD-2-Clause": "redistribution and use",
                   "ISC": "permission to use, copy, modify"}


def source_inventory(manifest: Path | None) -> dict:
    result = {}
    local = {"Click": "Click", "Flask": "Flask", "RealWorld": "realworld", "2048": "2048"}
    for split in SPLITS:
        for row in read_rows(V2 / f"{split}.jsonl"):
            project = row["project_name"]
            if project in local:
                notice = "LICENSE" if project == "RealWorld" else "LICENSE.txt"
                result.setdefault(project, dict(repo=row["repository"], revision=row["commit_sha"], split=split,
                                               path=local[project], license=row["license"], license_path=notice,
                                               source_family=row["repository"]))
    for name, (repo, revision, license_name, notice, split) in SOURCES.items():
        href = f"https://github.com/{repo}.git"
        result[name] = dict(repo=href, revision=revision, split=split, path=name,
                            license=license_name, license_path=notice, source_family=href)
    if manifest:
        for name, spec in json.loads(manifest.read_text(encoding="utf-8")).items():
            if name in result or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
                raise ValueError(f"Unexpected source name: {name}")
            if (not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+\.git", spec["repo"])
                    or not re.fullmatch(r"[a-f0-9]{40}", spec["revision"]) or spec["split"] not in SPLITS
                    or not spec["source_family"] or spec["license"] not in LICENSE_MARKERS
                    or not re.fullmatch(r"[\w.-]+", spec["license_path"])):
                raise ValueError(f"Invalid public source manifest: {name}")
            result[name] = {**spec, "path": name}
    partitions = {}
    for spec in result.values():
        for key in (spec["repo"], spec["source_family"]):
            key = key.strip().casefold().rstrip("/").removesuffix(".git")
            if partitions.setdefault(key, spec["split"]) != spec["split"]:
                raise ValueError("Source repository or family is assigned to multiple partitions")
    return result


def source_path(spec):
    return ROOT / "work" / spec["path"]


def checked_license(spec):
    text = blob(source_path(spec), spec["revision"], spec["license_path"])
    if not text or LICENSE_MARKERS[spec["license"]] not in " ".join(text).casefold():
        raise ValueError(f"License does not match pinned source: {spec['repo']}")
    return text


def fetch_sources(inventory):
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for spec in inventory.values():
        directory = source_path(spec)
        if directory.is_symlink() or not directory.resolve().is_relative_to((ROOT / "work").resolve()):
            raise ValueError("Source directory escapes the collection root")
        if not directory.exists():
            directory.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "--bare", str(directory)], check=True, timeout=30, env=environment)
        exists = subprocess.run(["git", "-C", str(directory), "cat-file", "-e", spec["revision"] + "^{commit}"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, env=environment)
        if exists.returncode:
            subprocess.run(["git", "-C", str(directory), "fetch", "--no-tags", "--depth", "1",
                            spec["repo"], spec["revision"]], check=True, timeout=180, env=environment)
        checked_license(spec)


def discover_spans(path, lines):
    if path.endswith(".py"):
        try:
            source = ast.parse("\n".join(lines), filename=path)
        except (SyntaxError, RecursionError):
            return
        for node in ast.walk(source):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.end_lineno:
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                yield start, min(node.end_lineno, start + 29), node.name
        return
    for index, line in enumerate(lines, 1):
        if DECLARATION.match(line):
            yield index, min(index + 19, len(lines)), line.strip()[:150]


def collect_source(project, spec):
    checked_license(spec)
    directory, revision = source_path(spec), spec["revision"]
    tree = subprocess.run(["git", "-C", str(directory), "ls-tree", "-r", "--name-only", "-z", revision],
                          capture_output=True, check=True, timeout=60).stdout.decode("utf-8")
    for path in tree.split("\0"):
        relative = PurePosixPath(path)
        if relative.suffix not in SUFFIXES or SKIP.intersection(relative.parts):
            continue
        try:
            lines = blob(directory, revision, path)
        except UnicodeDecodeError:
            continue
        if not lines or len(lines) > 8000:
            continue
        for start, end, symbol in discover_spans(path, lines):
            while end > start and not lines[end - 1].strip():
                end -= 1
            evidence = evidence_at(directory, revision, path, start, end)
            content = evidence["content"]
            if not 70 <= len(content) <= 1800 or SENSITIVE.search(content):
                continue
            yield {"id": fingerprint(f"{spec['repo']}:{revision}:{path}:{start}:{end}")[:24],
                   "project": project, "repository": spec["repo"], "commit_sha": revision,
                   "split": spec["split"], "symbol": symbol, "evidence": evidence,
                   "evidence_sha256": fingerprint(content), "status": "pending_review"}


def collect(inventory, limit):
    seen = {fingerprint(" ".join(e["content"].split())) for split in SPLITS for row in read_rows(V2 / f"{split}.jsonl")
            for e in row["evidence"]}
    streams = deque(collect_source(name, spec) for name, spec in inventory.items())
    used = 0
    while streams and used < limit:
        candidates = streams.popleft()
        row = next(candidates, None)
        if row is None:
            continue
        streams.append(candidates)
        key = fingerprint(" ".join(row["evidence"]["content"].split()))
        if key not in seen:
            seen.add(key)
            used += 1
            yield row


def accepted_reviews(inventory, queue, reviews):
    by_id = {row["id"]: row for row in read_rows(queue)}
    seen = set()
    for review in read_rows(reviews):
        if review.get("decision") != "accept":
            continue
        row = by_id[review["id"]]
        spec = inventory[row["project"]]
        checked_license(spec)
        e = row["evidence"]
        exact = evidence_at(source_path(spec), spec["revision"], e["path"], e["line_start"], e["line_end"])
        if (row["id"] in seen or not str(review.get("reviewer", "")).strip()
                or not str(review.get("rationale", "")).strip() or row["commit_sha"] != spec["revision"]
                or row["repository"] != spec["repo"] or row["split"] != spec["split"]
                or e != exact or review.get("evidence_sha256") != fingerprint(exact["content"])):
            raise ValueError(f"Stale or incomplete review receipt: {row['id']}")
        seen.add(row["id"])
        yield spec["split"], make_row(
            row["project"], spec["repo"], spec["revision"], spec["license"], review["task_type"],
            review["instruction"], review["answer"], [exact], source_family=spec["source_family"],
            review_receipt={"candidate_id": row["id"], "evidence_sha256": review["evidence_sha256"]})


def curated_v3(inventory):
    flask = inventory["Flask"]

    def flask_example(task, question, answer, spans):
        evidence = [evidence_at(source_path(flask), flask["revision"], *span) for span in spans]
        return make_row("Flask", flask["repo"], flask["revision"], flask["license"], task, question, answer, evidence)

    return [
        ("train", add("chi", "failure_recovery", "Khi handler panic, lớp phục hồi phản hồi thế nào?",
                      "Recoverer bắt panic, ghi log hoặc stack, và gửi HTTP 500 nếu Connection không phải Upgrade "
                      "[E1]. http.ErrAbortHandler được ném lại [E1].",
                      [("middleware/recoverer.go", 22, 46)])),
        ("train", add("chi", "runtime_limits", "Timeout gắn deadline và tạo 504 ở đâu?",
                      "Middleware tạo context timeout từ request. Hàm defer gọi cancel và ghi HTTP 504 nếu "
                      "ctx.Err() là DeadlineExceeded; handler kế tiếp nhận request đã gắn context đó [E1].",
                      [("middleware/timeout.go", 32, 48)])),
        ("test", flask_example("database_lifecycle", "SQLite được tái sử dụng hay mở lại sau mỗi lần gọi get_db?",
                               "get_db lưu connection vào g.db và trả lại cùng đối tượng trong context hiện tại [E1]. "
                               "close_db lấy db ra khỏi g và đóng nếu nó tồn tại [E2].",
                               [("examples/tutorial/flaskr/db.py", 9, 20), ("examples/tutorial/flaskr/db.py", 23, 30)])),
        ("test", flask_example("security_assessment", "Decorator này có chặn user chưa đăng nhập không, và có kiểm tra quyền admin không?",
                               "Wrapper chuyển người dùng chưa đăng nhập đến auth.login khi g.user là None. "
                               "Nếu có user, nó gọi view. Đoạn này chỉ chứng minh kiểm tra đăng nhập, không có điều kiện vai trò admin [E1].",
                               [("examples/tutorial/flaskr/auth.py", 19, 29)])),
        ("test", add("express", "runtime_lifecycle", "Express listen chuyển tham số và lỗi khởi động thế nào?",
                     "listen tạo HTTP server từ app. Nếu đối số cuối là hàm, nó được bọc bằng once và gắn làm error listener; "
                     "sau đó server.listen nhận các đối số [E1].",
                     [("lib/application.js", 598, 606)])),
    ]


def publish(inventory, queue, reviews, *, output=V3):
    old_stats = json.loads((V2 / "dataset_stats.json").read_text(encoding="utf-8"))
    for split in SPLITS:
        if hashlib.sha256((V2 / f"{split}.jsonl").read_bytes()).hexdigest() != old_stats["splits"][split]["sha256"]:
            raise ValueError(f"Frozen V2 checksum mismatch: {split}")
    splits = {name: read_rows(V2 / f"{name}.jsonl") for name in SPLITS}
    frozen = sum(map(len, splits.values()))
    extra = curated_v3(inventory)
    if reviews:
        extra.extend(accepted_reviews(inventory, queue, reviews))
    for split, row in extra:
        splits[split].append(row)
    validate_partition(splits, strict=True)
    pair_count = check_near_duplicates(splits)
    fingerprints = set()
    for rows in splits.values():
        for row in rows:
            key = fingerprint(" ".join(row["answer"].casefold().split()))
            if key in fingerprints:
                raise ValueError("Repeated reference answer")
            fingerprints.add(key)
    output.mkdir(exist_ok=True)
    license_dir = output / ("licenses" if output == V3 else "LICENSES")
    license_dir.mkdir(exist_ok=True)
    stats = {"frozen_v2": frozen, "total": sum(map(len, splits.values())), "new_accepted": len(extra),
             "target_train": 2000, "near_duplicate_cross_split_pairs": pair_count, "splits": {}}
    for name, rows in splits.items():
        target = output / f"{name}.jsonl"
        write_jsonl(target, rows)
        stats["splits"][name] = {"count": len(rows), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                                 "tasks": dict(Counter(row["task_type"] for row in rows)),
                                 "repositories": sorted({row["repository"] for row in rows})}
    for project in {row["project_name"] for records in splits.values() for row in records}:
        (license_dir / f"{project}.txt").write_text("\n".join(checked_license(inventory[project])) + "\n", encoding="utf-8")
    (output / "dataset_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "collect", "publish"])
    parser.add_argument("--limit", type=int, default=3000)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    inventory = source_inventory(args.manifest)
    if args.action == "fetch":
        fetch_sources(inventory)
        print(json.dumps({"pinned_sources_ready": len(inventory)}))
    elif args.action == "collect":
        if not 1 <= args.limit <= 20000:
            parser.error("--limit must be 1–20000")
        rows = list(collect(inventory, args.limit))
        args.queue.parent.mkdir(parents=True, exist_ok=True)
        write_jsonl(args.queue, rows)
        print(json.dumps({"pending_review": len(rows), "by_project": Counter(row["project"] for row in rows)}))
    else:
        print(json.dumps(publish(inventory, args.queue, args.reviews), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
