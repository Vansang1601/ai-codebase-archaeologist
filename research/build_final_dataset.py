"""Publish source-verified references and a traceable queue for human approval."""
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from build_dataset_v3 import DEFAULT_QUEUE, ROOT, SPLITS, checked_license, collect_source, publish, source_inventory
from build_dataset_v1 import write_jsonl
from prepare_dataset import read_rows
from verify_candidates import verify

OUT = ROOT / "dataset_final"
FIELDS = ("sample_id", "task_type", "language", "repository", "split", "verification_status",
          "review_status", "commit_sha", "instruction", "input", "expected_output", "location",
          "evidence", "source_license", "reason")
LANGUAGES = {".py": "Python", ".go": "Go", ".js": "JavaScript", ".ts": "TypeScript",
             ".tsx": "TypeScript", ".sql": "SQL", ".java": "Java", ".cs": "C#", ".php": "PHP"}


def review_row(row, split):
    evidence = row["evidence"]
    if isinstance(evidence, dict):
        evidence = [evidence]
    languages = sorted({LANGUAGES.get(Path(e["path"]).suffix, "Other") for e in evidence})
    return dict(sample_id=row["id"], task_type=row.get("task_type", ""), language=", ".join(languages),
                repository=row["repository"], split=split, commit_sha=row["commit_sha"],
                verification_status=row.get("verification_status", "VERIFIED"),
                review_status="AWAITING_USER_APPROVAL", instruction=row.get("instruction", ""),
                input=json.dumps(row["input"], ensure_ascii=False) if "input" in row else "",
                expected_output=row.get("answer", ""), source_license=row.get("license", ""),
                location="\n".join(f'{e["path"]}:{e["line_start"]}-{e["line_end"]}' for e in evidence),
                evidence="\n\n".join(e["content"] for e in evidence), reason=row.get("reason", ""))


def html_review(rows):
    labels = ("task_type", "language", "repository", "split", "verification_status")
    filters = "".join(f'<label>{key}<select data-key="{key}"><option value="">Tất cả</option>' +
                      "".join(f'<option>{escape(value)}</option>' for value in sorted({r[key] for r in rows} - {""})) +
                      '</select></label>' for key in labels)
    keys = {key: FIELDS.index(key) for key in labels}
    body = "".join("<tr>" + "".join(f"<td>{escape(str(row[key]))}</td>" for key in FIELDS) + "</tr>" for row in rows)
    return f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>Duyệt dataset Archaeologist</title>
<style>body{{font:15px system-ui;margin:24px;color:#233b50}}label{{display:inline-grid;margin:0 12px 12px 0}}
.scroll{{overflow:auto;height:75vh}}table{{border-collapse:collapse}}td,th{{padding:8px;border-bottom:1px solid #d8e1e8}}
th{{position:sticky;top:0;background:#233b50;color:white}}td{{vertical-align:top;white-space:pre-wrap;min-width:105px}}
td:nth-child(n+9):nth-child(-n+13){{min-width:330px}}tr:nth-child(even){{background:#f4f7fa}}</style>
<h1>Duyệt dataset Archaeologist</h1>{filters}<p id="count"></p><div class="scroll"><table>
<thead><tr>{''.join(f'<th>{key}</th>' for key in FIELDS)}</tr></thead><tbody>{body}</tbody></table></div>
<script>const cols={json.dumps(keys)}, filters=[...document.querySelectorAll('select')], rows=[...document.querySelectorAll('tbody tr')];
function apply(){{let n=0;for(const row of rows){{row.hidden=filters.some(f=>f.value && row.cells[cols[f.dataset.key]].textContent!==f.value);if(!row.hidden)n++;}}
document.getElementById('count').textContent=n+' / '+rows.length+' mẫu';}}
filters.forEach(f=>f.addEventListener('change',apply));apply();</script></html>"""


def main():
    inventory = source_inventory(ROOT / "final_sources.json")
    new_sources = tuple(json.loads((ROOT / "final_sources.json").read_text(encoding="utf-8")))
    additional_train = tuple(project for project in new_sources if inventory[project]["split"] == "train")
    original = read_rows(DEFAULT_QUEUE)
    seen = {row["id"] for row in original}
    expanded = [row for project in new_sources for row in collect_source(project, inventory[project])
                if row["id"] not in seen]
    queue = original + expanded
    dispositions = {}
    receipts, verification = verify(queue, inventory, eligible_holdouts=new_sources,
                                    additional_train_sources=additional_train, dispositions=dispositions)
    validation_ids = {row["id"] for row in expanded if row["split"] == "validation"}
    by_task = defaultdict(list)
    for row in receipts:
        if row["id"] in validation_ids:
            by_task[row["task_type"]].append(row)
    # Preserve the original seven references and round-robin the new validation proofs.
    selected = {row["id"] for row in receipts if row["id"] not in validation_ids}
    room = 200 - len(read_rows(ROOT / "dataset_v2/validation.jsonl"))
    for index in range(max(map(len, by_task.values()), default=0)):
        for group in by_task.values():
            if room and index < len(group):
                selected.add(group[index]["id"])
                room -= 1
    for row in receipts:
        if row["id"] not in selected:
            dispositions[row["id"]] = "verified_validation_reserve"
    receipts = [row for row in receipts if row["id"] in selected]
    reserve = len(validation_ids.intersection(k for k, v in dispositions.items() if v == "verified_validation_reserve"))
    verification["outcomes"]["accepted_static_proof"] -= reserve
    verification["outcomes"]["verified_validation_reserve"] = reserve
    OUT.mkdir(exist_ok=True)
    work = ROOT / "collection_runs"
    queue_path, receipts_path = work / "final-queue.jsonl", work / "final-receipts.jsonl"
    write_jsonl(queue_path, queue)
    write_jsonl(receipts_path, receipts)
    stats = publish(inventory, queue_path, receipts_path, output=OUT)
    published = [review_row(row, split) for split in SPLITS for row in read_rows(OUT / f"{split}.jsonl")]
    review = published[:]
    hard_failures = {"duplicate_candidate_id", "license_or_unknown_source", "source_manifest_mismatch",
                     "unsafe_path", "blob_range_or_hash_mismatch", "sensitive_pattern", "source_parse_failed"}
    rejected, candidates = [], []
    for row in queue:
        reason = dispositions[row["id"]]
        if reason == "accepted_static_proof":
            continue
        status = ("REJECTED" if reason in hard_failures else "PARTIALLY_VERIFIED"
                  if reason.startswith("proof_verified") or reason in
                  {"pending_task_balance", "pending_repeated_fact_pattern", "verified_validation_reserve"}
                  else "NEEDS_REVIEW")
        record = {**row, "reason": reason, "verification_status": status, "license": inventory[row["project"]]["license"]}
        if status == "REJECTED":
            record.pop("evidence", None)
            rejected.append(record)
            record = {**record, "evidence": [{**row["evidence"], "content": ""}]}
        else:
            candidates.append(record)
        review.append(review_row(record, row["split"]))
    write_jsonl(OUT / "candidates.jsonl", candidates)
    write_jsonl(OUT / "rejected_samples.jsonl", rejected)
    (OUT / "XEM_DATA_TRAIN.html").write_text(html_review(review), encoding="utf-8")
    write_jsonl(work / "final-review-rows.jsonl", review)
    manifest = {}
    for project, spec in inventory.items():
        notice = "\n".join(checked_license(spec)) + "\n"
        (OUT / "LICENSES" / f"{project}.txt").write_text(notice, encoding="utf-8")
        manifest[project] = {k: v for k, v in spec.items() if k != "path"}
        manifest[project]["notice"] = f"LICENSES/{project}.txt"
        manifest[project]["notice_sha256"] = sha256((OUT / manifest[project]["notice"]).read_bytes()).hexdigest()
    stats.update(approval="PENDING_USER_REVIEW", candidate_verification=verification,
                 pending=len(candidates), rejected=len(rejected), goals={"train": 1000, "validation": 100, "test": 200})
    for name, content in (("dataset_stats.json", stats), ("SOURCE_MANIFEST.json", manifest)):
        (OUT / name).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tasks = sorted({r["task_type"] for r in published})
    counts = Counter((r["task_type"], r["split"]) for r in published)
    coverage = ["# Độ bao phủ dataset", "", "| Tác vụ | Train | Validation | Test |", "|---|---:|---:|---:|"]
    coverage.extend(f'| {task} | ' + ' | '.join(str(counts[task, split]) for split in SPLITS) + ' |' for task in tasks)
    (OUT / "DATASET_COVERAGE.md").write_text("\n".join(coverage) + "\n", encoding="utf-8")
    totals = "\n".join(f'- {s} — {stats["splits"][s]["count"]}' for s in SPLITS)
    outcomes = "\n".join(f"- {reason} — {n}" for reason, n in verification["outcomes"].most_common())
    (OUT / "DATASET_QUALITY_REPORT.md").write_text(
        f"# Chất lượng dataset\n\nChờ người dùng duyệt trước khi huấn luyện.\n\n{totals}\n\n"
        f"Đã kiểm {verification['candidates']} ứng viên theo Git blob và quy tắc AST.\n\n{outcomes}\n\n"
        "Quy tắc test contract đọc assertion từ source. Lượt xuất này không tạo kết quả chạy test cho bản sửa. "
        "Các kỹ năng hội thoại, sửa lỗi, điều hướng và điều phối công cụ cần thêm dữ liệu đánh giá độc lập.\n",
        encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
