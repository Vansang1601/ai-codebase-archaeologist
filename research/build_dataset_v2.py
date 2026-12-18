"""Build V2 from frozen V1, licensed Git snapshots and source-checked labels."""
from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from itertools import combinations
from pathlib import Path

from build_dataset_v1 import ROOT, SENSITIVE, blob, evidence_at, source_dir, verified, write_jsonl
from prepare_dataset import read_rows, validate, validate_partition

OUTPUT = ROOT / "dataset_v2"
PILOT = ROOT / "dataset_v1"
SPLITS = ("train", "validation", "test")
SOURCES = {
    "chi": ("go-chi/chi", "71307f9b7e4e9527638bc951c42b782cd1560331", "MIT", "LICENSE", "train"),
    "express": ("expressjs/express", "cd7d4397c398a3f3ecadeaf9ef6ac1377bd414c4", "MIT", "LICENSE", "test"),
    "itsdangerous": ("pallets/itsdangerous", "096c8d42545d3b68ea21a4f890fb2b2d8979c0bd", "BSD-3-Clause", "LICENSE.txt", "train"),
}


def fingerprint(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def check_near_duplicates(splits):
    """Reject substantial copied snippets even when paths and whitespace differ."""
    windows = {}
    for name, rows in splits.items():
        unique = {}
        for row in rows:
            for evidence in row["evidence"]:
                terms = re.findall(r"[A-Za-z_][A-Za-z_0-9]*|\d+|[^\s\w]", evidence["content"].casefold())
                if len(terms) >= 30:
                    unique.setdefault(tuple(terms), row["id"])
        windows[name] = [(key, {tokens[i:i+5] for i in range(len(tokens) - 4)})
                         for tokens, key in unique.items()]
    comparisons = 0
    for left, right in combinations(windows, 2):
        for left_id, a in windows[left]:
            for right_id, b in windows[right]:
                comparisons += 1
                if len(a & b) / len(a | b) >= 0.82:
                    raise ValueError(f"Near-duplicate evidence: {left_id} and {right_id}")
    return comparisons


def make_row(project, repo, revision, license_name, task, question, answer, evidence, **labels):
    row = dict(id=fingerprint(f"{revision}:{task}:{question}")[:24], repository=repo, project_name=project,
               commit_sha=revision, license=license_name, reviewed=True, task_type=task, instruction=question,
               answer=answer, evidence=evidence, verification="pinned_evidence_and_v2_reference", **labels)
    validate(row)
    if SENSITIVE.search(json.dumps(row, ensure_ascii=False)):
        raise ValueError(f"Sensitive pattern in {project} {row['id']}")
    return row


def add(project, task, question, answer, spans, **labels):
    repo, revision, license_name, _, _ = SOURCES[project]
    directory = ROOT / "work" / project
    evidence = [evidence_at(directory, revision, *span) for span in spans]
    return make_row(project, f"https://github.com/{repo}.git", revision, license_name, task, question,
                    answer, evidence, **labels)


def new_examples():
    return [
        add("chi", "technology", "cn? module này yêu cầu phiên bản Go nào?",
            "go.mod khai báo module github.com/go-chi/chi/v5 và chỉ thị go 1.20 [E1].",
            [("go.mod", 1, 5)]),
        add("chi", "api_endpoints", "What is the difference between the Method and Get route registration APIs?",
            "Method normalizes the method to uppercase and looks it up before registering the handler [E1]. "
            "Get registers mGET directly [E2]. These are router registration APIs, and their declarations do not name any application endpoints.",
            [("mux.go", 133, 139), ("mux.go", 161, 163)], gold_intents=["api"]),
        add("chi", "exception_handling", "method la STRANGE thi bao loi o dau?",
            "mux.go:133-139 tra method đã viết hoa trong methodMap. Nếu không có khóa, Method panic với thông báo "
            "HTTP method không được hỗ trợ trước khi gọi mx.handle [E1].",
            [("mux.go", 133, 139)]),
        add("chi", "architecture", "How is a subrouter wired by Route?",
            "Route rejects a nil callback, allocates a router, runs the callback with it and calls Mount using the supplied pattern [E1].",
            [("mux.go", 278, 286)]),
        add("chi", "performance_assessment", "Đo độ nhanh của ServeHTTP từ code này được không? Có tối ưu tĩnh nào?",
            "Nếu request đã có routing context, ServeHTTP dùng handler hiện tại. Nếu chưa có, code lấy context từ pool "
            "và reset trước khi dùng. Đây là dấu hiệu tái sử dụng đối tượng; không có phép đo độ trễ hay thông lượng trong evidence [E1].",
            [("mux.go", 63, 83)]),
        add("chi", "multitask", "api + nếu callback nil thì sao?",
            "API Route nhận pattern và callback khai báo subrouter. Nó tạo subrouter rồi mount theo pattern. "
            "Nếu callback nil, Route panic trước khi tạo subrouter [E1].",
            [("mux.go", 278, 286)], gold_intents=["api", "diagnose"]),
        add("chi", "docs_drift", "Doc Route nói gọi Mount, mã có làm vậy không?",
            "Có. Phần mô tả gọi đây là cách rút gọn của Mount [E1]; thân hàm gọi mx.Mount(pattern, subRouter) "
            "sau khi callback cấu hình subrouter [E2].",
            [("mux.go", 276, 277), ("mux.go", 282, 286)]),
        add("express", "feature_detection", "Which middleware entry points are publicly exported?",
            "Exports include json, raw, text and urlencoded from bodyParser, and static from serve-static [E1].",
            [("lib/express.js", 77, 81)], gold_features=["json","raw","text","urlencoded","static"]),
        add("express", "data_flow", "be luong request chạy từ application function sang router thế nào?",
            "Function app forwards req, res and next to app.handle [E1]. The handler prepares the request and "
            "response and delegates to this.router.handle(req, res, done) [E2].",
            [("lib/express.js", 36, 42), ("lib/application.js", 152, 177)]),
        add("express", "dependency_graph", "Which local modules supply the prototypes used by createApplication?",
            "The application prototype comes from ./application, with request and response prototypes imported from ./request and ./response [E1]. "
            "createApplication mixes in the application prototype and creates derived request/response prototype objects [E2].",
            [("lib/express.js", 16, 21), ("lib/express.js", 36, 55)]),
        add("express", "tool_selection", "I need to locate registered HTTP endpoints in the indexed project; return the read-only task as JSON.",
            '{"tasks":["api"],"reason":"The task is route discovery; the factory delegates request dispatch [E1]."}',
            [("lib/application.js", 152, 177)], gold_intents=["api"], gold_tools=["api"]),
        add("express", "multiturn", "file nao? neu khong truyen callback thi sao?",
            "lib/application.js:152-157. app.handle uses the provided callback or creates a finalhandler with the app environment and logerror [E1].",
            [("lib/application.js", 152, 157)], gold_markers=["lib/application.js", "finalhandler"],
            history=[{"role":"user","content":"Trace the Express application handler."},
                     {"role":"assistant","content":"The app function delegates to app.handle."}]),
        add("express", "bug_localization", "loi callback function required o dau khi dang ky template engine?",
            "lib/application.js:294-297. app.engine throws this error when typeof fn is not function [E1].",
            [("lib/application.js", 294, 297)], gold_markers=["lib/application.js", "294", "fn"]),
        add("itsdangerous", "overview_summary", "Dự án này là package gì và metadata yêu cầu runtime nào?",
            "Metadata mô tả itsdangerous là gói chuyển dữ liệu an toàn qua môi trường không tin cậy; version 2.2.0 "
            "và requires-python >=3.8 [E1]. Package là Python; đoạn metadata không chứng minh triển khai ứng dụng web.",
            [("pyproject.toml", 1, 16)]),
        add("itsdangerous", "bug_localization", "lỗi j: timestamp missing được ném ở mô-đun nào?",
            "src/itsdangerous/timed.py:102-106. Khi result không có dấu phân cách, code ném lỗi chữ ký đã giữ lại "
            "nếu có, hoặc tạo BadTimeSignature với thông báo timestamp missing [E1].",
            [("src/itsdangerous/timed.py", 102, 106)],
            gold_markers=["src/itsdangerous/timed.py", "BadTimeSignature"]),
        add("itsdangerous", "tool_selection", "Chọn tác vụ chỉ đọc để tìm nguyên nhân timestamp missing và vị trí raise. JSON.",
            '{"tasks":["diagnose","locate"],"reason":"The missing separator reaches a raise in timed.py [E1]."}',
            [("src/itsdangerous/timed.py", 102, 106)], gold_intents=["diagnose","locate"]),
    ]


def recovered_examples(pilot):
    """Recover old public source snippets using AST-derived behavior facts and fresh references."""
    retained = {row["id"] for rows in pilot.values() for row in rows}
    manifests = {"Click": "train", "Flask": "test"}
    prior = read_rows(ROOT / "data/reviewed.jsonl")
    used = {(r["project_name"], e["path"], e["line_start"]) for rows in pilot.values()
            for r in rows for e in r["evidence"][:1]}
    for row in prior:
        project = row["project_name"]
        if project not in manifests or row["id"] in retained or row["task_type"] != "code_and_description":
            continue
        old = row["evidence"][0]
        if not old["path"].endswith(".py") or not verified(row):
            continue
        path = old["path"]
        revision = row["commit_sha"]
        directory = source_dir(project)
        lines = blob(directory, revision, path)
        syntax = ast.parse("\n".join(lines), filename=path)
        matches = [item for item in ast.walk(syntax) if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and old["line_start"] <= item.lineno <= old["line_start"] + 3]
        if len(matches) != 1:
            continue
        node = matches[0]
        key = (project, path, node.lineno)
        size = node.end_lineno - node.lineno + 1
        if key in used or not 3 <= size <= 32:
            continue
        evidence = evidence_at(directory, revision, path, node.lineno, node.end_lineno)
        if len(evidence["content"]) > 1500:
            continue
        arguments = [a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)]
        direct = [stmt for stmt in node.body if isinstance(stmt, (ast.Return, ast.Raise))]
        if not direct or not arguments:
            continue
        facts = []
        for stmt in direct:
            value = stmt.value if isinstance(stmt, ast.Return) else stmt.exc
            text = ast.unparse(value) if value else ""
            if 0 < len(text) <= 130:
                facts.append(f"{'return' if isinstance(stmt, ast.Return) else 'raise'} `{text}`")
        if not facts:
            continue
        used.add(key)
        answer = (f"`{node.name}` khai báo các tham số: {', '.join(arguments)}. "
                  f"Ở cấp thân hàm, mã có {', '.join(facts)} [E1].")
        yield manifests[project], make_row(
            project, row["repository"], revision, row["license"], "source_behavior",
            f"Đọc `{path}:{node.lineno}-{node.end_lineno}`: `{node.name}` nhận tham số nào và có return/raise trực tiếp nào?",
            answer, [evidence], legacy_id=row["id"], verification_kind="ast_relabel")


def historical_click_examples():
    """Replay a specific public correctness patch, not generated or repository-supplied commands."""
    directory = source_dir("Click")
    before = "9ce8bd84a66526e194668e8d4a05c45dd5b067a4"
    after = "fdc6b020465751d26f9e74a707f2c058b0dd251f"
    path = "src/click/testing.py"
    repo = "https://github.com/pallets/click.git"
    command = ["git", "-C", str(directory)]
    subject = subprocess.check_output([*command, "show", "-s", "--format=%s", after], text=True).strip()
    if not subject.endswith("(#2733)"):
        raise ValueError("Historical PR reference changed")
    patch = subprocess.check_output([*command, "diff", before, after, "--", path]).decode("utf-8")
    encoded = patch.encode("utf-8")
    program = """
import sys
sys.path.insert(0, sys.argv[1])
from click import _compat
from click.testing import CliRunner
original = _compat.should_strip_ansi
with CliRunner().isolation():
    assert _compat.should_strip_ansi is not original
raise SystemExit(0 if _compat.should_strip_ansi is original else 17)
"""
    with tempfile.TemporaryDirectory(prefix="archaeologist-click-replay-") as raw:
        sandbox = Path(raw)
        archive = subprocess.check_output([*command, "archive", before, "src/click"])
        with tarfile.open(fileobj=io.BytesIO(archive)) as package:
            package.extractall(sandbox, filter="data")

        def check():
            return subprocess.run([sys.executable, "-I", "-B", "-c", program, str(sandbox / "src")],
                                  cwd=sandbox, timeout=20, capture_output=True).returncode

        before_result = check()
        subprocess.run(["git", "apply", "--check", "-"], input=encoded, cwd=sandbox, check=True)
        subprocess.run(["git", "apply", "-"], input=encoded, cwd=sandbox, check=True)
        after_result = check()
        if (before_result, after_result) != (17, 0):
            raise ValueError(f"Historical regression replay did not reproduce: {before_result}, {after_result}")

    evidence = [evidence_at(directory, before, path, 309, 319),
                evidence_at(directory, before, path, 343, 349)]
    verification = {"kind": "isolated_source_replay", "before_exit": before_result, "after_exit": after_result,
                    "applied_commit": after, "patch_sha256": hashlib.sha256(encoded).hexdigest()}
    fixed_regions = [evidence_at(directory, after, path, 312, 320),
                     evidence_at(directory, after, path, 346, 351)]
    yield make_row(
        "Click", repo, before, "BSD-3-Clause", "code_repair",
        "CliRunner isolation rời context nhưng _compat.should_strip_ansi vẫn bị thay. Tạo unified diff sửa phần khôi phục.",
        "Lưu hàm gốc trước ghi đè [E1] và khôi phục trong finally [E2].\n\n```diff\n" + patch.rstrip() + "\n```",
        evidence, runtime_verification=verification)
    yield make_row(
        "Click", repo, after, "BSD-3-Clause", "patch_validation",
        "Kiểm tra cách khôi phục trạng thái của CliRunner và nói rõ cần kiểm thử gì.",
        "Bản sửa giữ tham chiếu gốc trước khi ghi đè [E1] và gán lại trong finally [E2]. "
        "Regression check cần xác nhận đối tượng hàm sau khi thoát isolation giống đối tượng trước khi vào.",
        fixed_regions, runtime_verification=verification)
    yield make_row(
        "Click", repo, after, "BSD-3-Clause", "git_pull_request",
        f"Commit {after[:8]} của PR #2733 thay đổi điều gì trong CliRunner?",
        "Nó thêm cặp lưu/khôi phục _compat.should_strip_ansi cho vùng isolation [E1] [E2].",
        fixed_regions, git_commit={"sha": after, "parent": before, "subject": subject, "pull_request": 2733})


def main():
    pilot = {split: read_rows(PILOT / f"{split}.jsonl") for split in SPLITS}
    splits = {name: list(rows) for name, rows in pilot.items()}
    for rows in pilot.values():
        if any(not verified(row) for row in rows):
            raise ValueError("Pilot provenance changed")
    for name, row in recovered_examples(pilot):
        splits[name].append(row)
    for row in new_examples():
        splits[SOURCES[row["project_name"]][-1]].append(row)
    splits["train"].extend(historical_click_examples())

    validate_partition(splits, strict=True)
    comparisons = check_near_duplicates(splits)
    OUTPUT.mkdir(exist_ok=True)
    notices = OUTPUT / "licenses"
    notices.mkdir(exist_ok=True)
    for existing in (PILOT / "licenses").glob("*.txt"):
        (notices / existing.name).write_bytes(existing.read_bytes())
    for project, (_, revision, license_name, license_path, _) in SOURCES.items():
        lines = blob(ROOT / "work" / project, revision, license_path)
        marker = "MIT License" if license_name == "MIT" else "Neither the name"
        if not lines or marker.casefold() not in "\n".join(lines).casefold():
            raise ValueError(f"Pinned license unverified: {project}")
        (notices / f"{project}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    stats = {"pilot_count": sum(map(len, pilot.values())), "total": sum(map(len, splits.values())),
             "near_duplicate_cross_split_pairs": comparisons,
             "recovered_legacy": sum("legacy_id" in row for rows in splits.values() for row in rows),
             "verified_historical_replays": 1,
             "new_sources": {name: dict(repository=source[0], revision=source[1], license=source[2], split=source[-1])
                             for name, source in SOURCES.items()}, "splits": {}}
    for name, rows in splits.items():
        target = OUTPUT / f"{name}.jsonl"
        write_jsonl(target, rows)
        stats["splits"][name] = {"count": len(rows), "tasks": dict(Counter(row["task_type"] for row in rows)),
                                 "repositories": sorted({row["repository"] for row in rows}),
                                 "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    (OUTPUT / "dataset_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
