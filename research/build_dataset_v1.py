"""Build a conservative, source-verified Colab pilot from pinned local Git objects."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

from prepare_dataset import read_rows, validate, validate_partition

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "data/reviewed.jsonl"
OUTPUT = ROOT / "dataset_v1"
PROJECTS = {
    "Click": ("Click", "train"),
    "2048": ("2048", "validation"),
    "Flask": ("Flask", "test"),
    "RealWorld": ("realworld", "test"),
}

# These test answers claimed an import that the pinned full importing file
# does not contain. The replacement labels concern the direct import only.
IMPACT_FIXES = {
    "71cfc8bc8133a47ca4ef9c31": "./api",
    "4c80550847e76637a6d79de1": "playwright.base",
}
REALWORLD_DIRECT = {
    "37d396ca04a80c053a22b970": "./helpers/auth",
    "d37adeb463b0d513790e63df": "./helpers/articles",
    "620a6b3f7d3af0bfdde8c893": "./helpers/comments",
}
SENSITIVE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|github_pat_[A-Za-z0-9_]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{25,}|(?:sk-|AKIA)[A-Za-z0-9]{20,}"
)


@lru_cache(maxsize=512)
def blob(directory: Path, revision: str, path: str) -> tuple[str, ...] | None:
    result = subprocess.run(
        ["git", "-C", str(directory), "show", f"{revision}:{path}"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False,
    )
    if result.returncode:
        return None
    return tuple(result.stdout.decode("utf-8").splitlines())


def source_dir(project: str) -> Path | None:
    if project == "AI-Codebase-Archaeologist":
        return ROOT.parent
    if project in PROJECTS:
        return ROOT / "work" / PROJECTS[project][0]
    return None


def evidence_at(directory: Path, revision: str, path: str, first: int, last: int) -> dict:
    lines = blob(directory, revision, path)
    if lines is None or not 1 <= first <= last <= len(lines):
        raise ValueError(f"Unavailable evidence: {path}:{first}-{last}")
    return {"path": path, "line_start": first, "line_end": last,
            "content": "\n".join(lines[first - 1:last])}


def verified(row: dict) -> bool:
    directory = source_dir(row["project_name"])
    if directory is None:
        return False
    try:
        return all(
            evidence_at(directory, row["commit_sha"], e["path"], e["line_start"], e["line_end"]) == e
            for e in row["evidence"]
        )
    except ValueError:
        return False


def one_example(rows: list[dict], project: str, task: str, instruction: str, answer: str, spans: list[tuple]) -> dict:
    original = next(row for row in rows if row["project_name"] == project)
    directory = source_dir(project)
    revision = original["commit_sha"]
    evidence = [evidence_at(directory, revision, *span) for span in spans]
    identifier = hashlib.sha256(f"{revision}:{task}:{instruction}".encode()).hexdigest()[:24]
    return dict(id=identifier, repository=original["repository"], project_name=project,
                commit_sha=revision, license=original["license"], reviewed=True,
                task_type=task, source_mode="pinned_git", instruction=instruction,
                answer=answer, evidence=evidence, verification="source_and_reference_checked")


def curated_examples(rows: list[dict]) -> list[dict]:
    path = "examples/tutorial/flaskr/schema.sql"
    click_results = subprocess.run(
        ["git", "-C", str(source_dir("Click")), "status", "--porcelain", "--untracked-files=no"],
        capture_output=True, check=True, text=True,
    )
    click_head = subprocess.check_output(["git", "-C", str(source_dir("Click")), "rev-parse", "HEAD"], text=True).strip()
    expected = next(row["commit_sha"] for row in rows if row["project_name"] == "Click")
    if click_results.stdout.strip() or click_head != expected:
        raise ValueError("Click runtime check requires a clean checkout at the pinned revision")
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
from click.globals import get_current_context
assert get_current_context(silent=True) is None
try:
    get_current_context()
except RuntimeError as error:
    assert str(error) == "There is no active click context."
else:
    raise AssertionError("Expected RuntimeError")
""", str(source_dir("Click") / "src")],
        capture_output=True, check=True,
    )
    diagnosis = one_example(
        rows, "Click", "bug_localization", "Vì sao callback ngoài phiên CLI báo There is no active click context? file nào?",
        "src/click/globals.py đọc phần tử cuối của stack theo thread. Khi stack thiếu hoặc rỗng, nhánh mặc định "
        "ném RuntimeError. Nếu caller chấp nhận không có context, silent=True trả về None [E1].",
        [("src/click/globals.py", 32, 38)],
    )
    diagnosis["runtime_verification"] = {"check": "get_current_context outside a CLI context",
                                        "exit_code": completed.returncode, "interpreter": sys.version.split()[0]}
    followup = one_example(
        rows, "Click", "multiturn", "file nao?",
        "src/click/globals.py, nơi nhánh xử lý stack vắng hoặc rỗng ném RuntimeError [E1].",
        [("src/click/globals.py", 32, 38)],
    )
    followup["history"] = [
        {"role": "user", "content": "Tôi gọi get_current_context bên ngoài callback và báo không có context."},
        {"role": "assistant", "content": "Trường hợp này đi qua nhánh xử lý stack context vắng hoặc rỗng."},
    ]
    examples = [
        diagnosis, followup,
        one_example(rows, "Click", "technology", "cn",
                    "Đây là gói Python. Metadata yêu cầu Python >=3.7; colorama là dependency trên Windows "
                    "và importlib-metadata được khai báo cho Python dưới 3.8 [E1].",
                    [("pyproject.toml", 8, 19)]),
        one_example(rows, "Click", "overview_summary", "Click dùng để làm gì?",
                    "Click là bộ công cụ Python cho CLI có thể ghép lệnh. Metadata gọi đây là toolkit cho "
                    "giao diện dòng lệnh; README liệt kê lệnh lồng nhau, tạo hướng dẫn và nạp subcommand theo nhu cầu [E1] [E2].",
                    [("pyproject.toml", 1, 5), ("README.md", 3, 16)]),
        one_example(rows, "Click", "architecture", "Nêu cách entry point public phân lớp lệnh và decorator.",
                    "Entry point tái xuất Command, Group, Context và các tham số từ core; command, group, "
                    "option và argument được tái xuất từ decorators [E1].",
                    [("src/click/__init__.py", 8, 27)]),
        one_example(rows, "Click", "feature_detection", "Phân biệt tính năng mô tả với cách hiện thực pass_context.",
                    "README mô tả lệnh lồng nhau và tự sinh trang trợ giúp [E1]. Tính năng truyền context "
                    "vào callback có triển khai trực tiếp: wrapper lấy context hiện tại và truyền làm đối số đầu [E2].",
                    [("README.md", 13, 16), ("src/click/decorators.py", 27, 35)]),
        one_example(rows, "Click", "flow_explain", "Khi wrapper pass_context được gọi thì đối số đi đâu?",
                    "Wrapper gọi get_current_context trước rồi truyền context, args và kwargs vào hàm gốc. "
                    "Hàm bọc được trả về qua update_wrapper [E1].",
                    [("src/click/decorators.py", 27, 35)]),
        one_example(rows, "Click", "docs_drift", "Docstring về silent có khớp nhánh xử lý nào?",
                    "Docstring nói mặc định ném RuntimeError nếu thiếu context [E1]. Mã bắt AttributeError "
                    "hoặc IndexError rồi ném khi silent=False; với silent=True, nhánh cuối trả về None [E2].",
                    [("src/click/globals.py", 27, 31), ("src/click/globals.py", 32, 38)]),
        one_example(rows, "Click", "quality_assessment", "Chấm 1 điểm nếu lỗi CLI mặc định ghi stderr; chấm 0 nếu không.",
                    "1/1 theo tiêu chí được yêu cầu. ClickException.show lấy get_text_stderr nếu file chưa được truyền "
                    "rồi dùng echo ghi thông báo vào file đó [E1].",
                    [("src/click/exceptions.py", 44, 52)]),
        one_example(rows, "Flask", "schema_erd", "Vẽ quan hệ ERD của schema hướng dẫn. Nêu bảng và khóa.",
                    "Bảng user có khóa chính id và username duy nhất [E1]. Bảng post có khóa chính id. "
                    "post.author_id bắt buộc và tham chiếu user.id, nên một user có thể có nhiều post [E2] [E1].",
                    [(path, 7, 11), (path, 13, 20)]),
        one_example(rows, "Flask", "schema_erd", "db dùng khóa nào để nối bài viết về tác giả?",
                    "Dùng post.author_id làm khóa ngoại tham chiếu user.id, khóa chính của user [E1].",
                    [(path, 7, 20)]),
        one_example(rows, "2048", "feature_detection", "web j, có backend trong đoạn khởi tạo này không?",
                    "Đoạn khởi tạo tạo GameManager cỡ 4 qua requestAnimationFrame, truyền bộ nhập liệu, "
                    "bộ hiển thị và lưu trữ. Đoạn này không chứng minh có backend [E1].",
                    [("js/application.js", 1, 4)]),
        one_example(rows, "2048", "dependency_graph", "file nào tạo GameManager và truyền những phụ thuộc nào?",
                    "js/application.js khởi tạo GameManager và truyền KeyboardInputManager, HTMLActuator, "
                    "LocalStorageManager [E1]. Constructor nhận ba thành phần và khởi tạo từng thành phần [E2].",
                    [("js/application.js", 1, 4), ("js/game_manager.js", 1, 7)]),
        one_example(rows, "2048", "business_logic", "giải thích kích thước bàn mặc định từ nơi khởi tạo",
                    "Giá trị 4 là đối số đầu tiên khi tạo GameManager [E1]; constructor lưu nó vào this.size [E2].",
                    [("js/application.js", 1, 4), ("js/game_manager.js", 1, 7)]),
    ]
    for row in examples:
        if row["task_type"] == "schema_erd":
            row["gold_relations"] = [["post", "author_id", "user", "id"]]
    return examples


def correct_impact(row: dict) -> dict:
    identifier = row["id"]
    first, second = row["evidence"]
    path = second["path"]
    if identifier in IMPACT_FIXES:
        # Include every line containing an import, with the complete multiline
        # import block for the two pinned TypeScript files.
        directory = source_dir(row["project_name"])
        end = 15 if path.endswith("articles.spec.ts") else 11
        second = evidence_at(directory, row["commit_sha"], path, 1, end)
        source = blob(directory, row["commit_sha"], path)
        if IMPACT_FIXES[identifier] in "\n".join(source):
            raise ValueError(f"Impact correction requires re-review: {identifier}")
        answer = (
            f"Chưa có bằng chứng về import trực tiếp từ `{first['path']}` [E1] trong danh sách import của "
            f"`{path}` [E2]. Cần bằng chứng cấu hình hoặc cạnh trung gian để kết luận tác động gián tiếp."
        )
    else:
        if REALWORLD_DIRECT[identifier] not in second["content"]:
            raise ValueError(f"Direct import unavailable: {identifier}")
        answer = (
            f"`{path}` [E2] có import helper từ `{first['path']}` [E1]. "
            f"Nếu đổi interface helper, kiểm tra các điểm gọi và chạy lại spec `{path}` [E2]."
        )
    # Drop the legacy input alias so it cannot contradict corrected evidence.
    return dict({k: v for k, v in row.items() if k != "input"}, answer=answer,
                evidence=[first, second], verification="source_and_reference_checked")


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


def main() -> None:
    rows = read_rows(SOURCE)
    original_review = {r["id"] for r in read_rows(ROOT / "data/reviewed_base_94.jsonl")}
    splits: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    decisions = []
    seen_answers = set()
    for row in rows:
        validate(row)
        matched = verified(row)
        project, task, identifier = (row[k] for k in ("project_name", "task_type", "id"))
        reason = "reference_review_pending"
        accepted = None
        if not matched:
            reason = "snapshot_unavailable_or_mismatch"
        elif project not in PROJECTS:
            reason = "workspace_source_excluded_from_bundle"
        elif identifier in IMPACT_FIXES or identifier in REALWORLD_DIRECT:
            accepted = correct_impact(row)
        elif identifier in original_review and task in {"code_and_description", "insufficient_evidence"}:
            accepted = dict(row, verification="legacy_review_and_git_match")
        elif task == "insufficient_evidence":
            accepted = dict(row, verification="source_matches_and_scoped_abstention")
        elif identifier == "b6e52816d4fb9f5c4e64e799":
            accepted = dict(row, verification="source_and_reference_checked")
        if accepted:
            key = " ".join(accepted["answer"].casefold().split())
            if SENSITIVE.search(json.dumps(accepted)):
                reason = "possible_sensitive_content"
            elif key in seen_answers:
                reason = "duplicate_reference"
            else:
                seen_answers.add(key)
                validate(accepted)
                splits[PROJECTS[project][1]].append(accepted)
                reason = "corrected" if identifier in IMPACT_FIXES else "accepted"
        decisions.append(dict(id=identifier, project=project, task=task, source_verified=matched, decision=reason))
    additions = curated_examples(rows)
    for row in additions:
        validate(row)
        if not verified(row) or SENSITIVE.search(json.dumps(row)):
            raise ValueError(f"New example failed publication checks: {row['id']}")
        splits[PROJECTS[row["project_name"]][1]].append(row)
    validate_partition(splits, strict=True)
    OUTPUT.mkdir(exist_ok=True)
    write_jsonl(OUTPUT / "legacy_review_ledger.jsonl", decisions)
    notices = OUTPUT / "licenses"
    notices.mkdir(exist_ok=True)
    for project in PROJECTS:
        row = next(row for row in rows if row["project_name"] == project)
        name = "LICENSE" if project == "RealWorld" else "LICENSE.txt"
        lines = blob(source_dir(project), row["commit_sha"], name)
        if not lines:
            raise ValueError(f"Missing pinned license for {project}")
        (notices / f"{project}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, records in splits.items():
        write_jsonl(OUTPUT / f"{name}.jsonl", records)
    stats = {
        "legacy_count": len(rows),
        "added_examples": len(additions),
        "legacy_source_matches": sum(row["source_verified"] for row in decisions),
        "legacy_decisions": dict(Counter(row["decision"] for row in decisions)),
        "total": sum(map(len, splits.values())),
        "splits": {name: {"count": len(records), "tasks": dict(Counter(r["task_type"] for r in records)),
                          "repositories": sorted({r["repository"] for r in records}),
                          "sha256": hashlib.sha256((OUTPUT / f"{name}.jsonl").read_bytes()).hexdigest()}
                   for name, records in splits.items()},
    }
    (OUTPUT / "dataset_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
