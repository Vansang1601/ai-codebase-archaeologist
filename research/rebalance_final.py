"""Select by research quota without re-labeling weak signals as stronger tasks."""
from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
from shutil import copy2, copytree

from build_dataset_v1 import write_jsonl
from build_final_dataset import html_review, review_row
from prepare_dataset import read_rows, validate_partition

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "dataset_final"
OUTPUT = ROOT / "dataset_final_balanced"
GROUPS = {
    "source_project_overview": (250, {"overview_summary"}),
    "business_features": (200, {"business_logic", "feature_detection"}),
    "code_levels": (200, {"source_behavior", "source_return_expression", "architecture_inheritance", "technology"}),
    "architecture_flow": (150, {"architecture", "flow_explain", "data_flow"}),
    "database_erd_api": (150, {"database_lifecycle", "schema_erd", "api_endpoints", "api_declaration", "schema_relationship"}),
    "files_dependencies": (150, {"dependency_edge", "dependency_graph", "file_importance"}),
    "git_impact": (100, {"git_pull_request", "impact_analysis", "git_history"}),
    "bug_localization": (150, {"bug_localization", "bug_detection"}),
    "verified_repair": (150, {"patch_validation", "code_repair"}),
    "security_performance_debt": (100, {"security_assessment", "performance_assessment", "technical_debt", "runtime_limits"}),
    "evaluation_docs": (100, {"quality_assessment", "docs_drift", "code_optimization", "code_and_description"}),
    "chat_tools_navigation": (300, {"multiturn", "multitask", "tool_selection", "insufficient_evidence",
                                     "usage_guide", "navigation", "failure_recovery"}),
}
DOCS = {".md", ".rst", ".adoc", ".txt"}


def source_only(row):
    return (row.get("source_mode") != "code_and_description"
            and row["task_type"] not in {"code_and_description", "docs_drift"}
            and all(Path(item["path"]).suffix.lower() not in DOCS for item in row["evidence"]))


def classify(row):
    task = row["task_type"]
    for group, (_, tasks) in GROUPS.items():
        if task not in tasks:
            continue
        if group == "source_project_overview" and not source_only(row):
            return None
        if group == "verified_repair":
            result = row.get("test_results")
            if not isinstance(result, dict) or result.get("executed") is not True or result.get("passed") is not True:
                return None
        return group
    # A statically observed exception is not a confirmed bug. A test assertion is not an executed test.
    return None


def main():
    rows = read_rows(SOURCE / "train.jsonl")
    pools = defaultdict(lambda: defaultdict(deque))
    for row in rows:
        group = classify(row)
        if group:
            pools[group][(row["task_type"], row["repository"])].append(row)
    chosen, counts = [], Counter()
    for group, (quota, _) in GROUPS.items():
        streams = deque(pools[group][key] for key in sorted(pools[group]))
        evidence_seen = set()
        while streams and counts[group] < quota:
            stream = streams.popleft()
            row = stream.popleft()
            if stream:
                streams.append(stream)
            evidence = tuple(sorted(" ".join(e["content"].split()) for e in row["evidence"]))
            if evidence in evidence_seen:
                continue
            evidence_seen.add(evidence)
            chosen.append(row)
            counts[group] += 1
    kept = {r["id"] for r in chosen}
    core_count = len(chosen)
    supplemental = Counter()
    used_evidence = {" ".join(e["content"].split()) for row in chosen for e in row["evidence"]}
    limits = {"test_contract": 200, "exception_localization": 125, "dependency_edge": 60}
    queues = defaultdict(deque)
    for row in rows:
        if row["id"] not in kept and row["task_type"] in limits:
            queues[row["task_type"], row["repository"]].append(row)
    active = deque(queues.values())
    while active:
        queue = active.popleft()
        row = queue.popleft()
        task = row["task_type"]
        evidence = {" ".join(e["content"].split()) for e in row["evidence"]}
        if supplemental[task] < limits[task] and not used_evidence.intersection(evidence):
            chosen.append(row)
            kept.add(row["id"])
            supplemental[task] += 1
            used_evidence.update(evidence)
        if queue and supplemental[task] < limits[task]:
            active.append(queue)
    reserve = [r for r in rows if r["id"] not in kept]
    splits = {"train": chosen, **{name: read_rows(SOURCE / f"{name}.jsonl") for name in ("validation", "test")}}
    validate_partition(splits, strict=True)
    OUTPUT.mkdir(exist_ok=True)
    write_jsonl(OUTPUT / "train.jsonl", chosen)
    write_jsonl(OUTPUT / "train_reserve.jsonl", reserve)
    for name in ("validation.jsonl", "test.jsonl", "SOURCE_MANIFEST.json"):
        copy2(SOURCE / name, OUTPUT / name)
    copytree(SOURCE / "LICENSES", OUTPUT / "LICENSES", dirs_exist_ok=True)
    metrics = {
        "approval": "PENDING_USER_REVIEW", "original_train": len(rows), "train_reserve": len(reserve),
        "core_count": core_count, "supplemental_tasks": dict(supplemental),
        "source_only": sum(map(source_only, chosen)), "source_only_fraction": sum(map(source_only, chosen)) / len(chosen),
        "quotas": {key: {"target": quota, "selected": counts[key], "gap": quota - counts[key]}
                   for key, (quota, _) in GROUPS.items()},
        "splits": {name: {"count": len(data), "sha256": sha256((OUTPUT / f"{name}.jsonl").read_bytes()).hexdigest(),
                          "tasks": dict(Counter(r["task_type"] for r in data))}
                   for name, data in splits.items()},
    }
    (OUTPUT / "dataset_stats.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    lines = ["# Phân bổ theo chỉ tiêu nghiên cứu", "", "| Nhóm | Mục tiêu | Số chọn | Thiếu |", "|---|---:|---:|---:|"]
    lines.extend(f"| {key} | {m['target']} | {m['selected']} | {m['gap']} |" for key, m in metrics["quotas"].items())
    lines.extend(["", f"Tập lõi gồm {core_count} mẫu. Tập bổ trợ gồm {sum(supplemental.values())} mẫu, "
                  "không tính vào chỉ tiêu năng lực chuyên biệt."])
    lines.extend(f"- {task} — {count}" for task, count in sorted(supplemental.items()))
    (OUTPUT / "DATASET_COVERAGE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUTPUT / "DATASET_QUALITY_REPORT.md").write_text(
        f"# Bản chọn cân bằng để duyệt\n\nChọn {len(chosen)} train, giữ {len(reserve)} trong kho mở rộng. "
        f"Source-only theo quy tắc bảo thủ đạt {metrics['source_only_fraction']:.1%}. "
        "Giữ nguyên byte của validation và test. Kiểm tra strict split đã qua. "
        "Các mẫu test contract và ngoại lệ tĩnh không được tính là sửa lỗi đã kiểm thử hoặc lỗi đã xác nhận. "
        "Hàng đợi 11.940 ứng viên tiếp tục nằm trong dataset_final/candidates.jsonl.\n", encoding="utf-8")
    review = [review_row(r, split) for split, data in {**splits, "reserve": reserve}.items() for r in data]
    for row in review:
        if row["split"] == "reserve":
            row["reason"] = "outside_research_quota_or_missing_task_proof"
    (OUTPUT / "XEM_DATA_TRAIN.html").write_text(html_review(review), encoding="utf-8")
    write_jsonl(ROOT / "collection_runs/final-balanced-review-rows.jsonl", review)
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
