import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from two_repos import split_two, write_rows
from app.research_data import make_candidate, make_adversarial_candidates, compute_dataset_stats, evidence, STRUCTURED_OUTPUT_FIELDS
import pytest


def records():
    rows = []
    for repo in ("flask", "click"):
        for i in range(5):
            c = evidence(f"src/{i}.py", f"def {repo}_{i}():\n    return {i}", 1, 2)
            d = evidence("README.md", f"{repo} description", 1, 1)
            row = make_candidate("https://github.com/pallets/" + repo, "a" * 40, repo, c, d, f"{repo}_{i}", "BSD-3-Clause")
            row.update(reviewed=True, answer="Function returns a value [E1].")
            rows.append(row)
    return rows


def test_two_repo_split_keeps_source_groups_disjoint():
    splits = split_two(records())
    assert sum(map(len, splits.values())) == 10
    assert all(len({x["repository"] for x in split}) == 2 for split in splits.values())
    groups = [{(x["repository"], x["group"]) for x in v} for v in splits.values()]
    assert not groups[0] & groups[1] and not groups[0] & groups[2] and not groups[1] & groups[2]


def test_near_duplicate_dedup_and_adversarial():
    rows = records()
    # Add whitespace-only near-duplicate of flask_0 in a different file
    c_dup = evidence("src/dup.py", "def   flask_0():\n    return   0", 1, 2)
    d = evidence("README.md", "flask description", 1, 1)
    dup = make_candidate("https://github.com/pallets/flask", "a" * 40, "flask", c_dup, d, "flask_0", "BSD-3-Clause")
    dup.update(reviewed=True, answer="Duplicate [E1].")
    rows.append(dup)
    splits = split_two(rows)
    assert sum(map(len, splits.values())) == 10

    adv = make_adversarial_candidates("https://github.com/pallets/flask", "a" * 40, "Flask", c_dup, d, "flask_0", "BSD-3-Clause")
    assert {x["task_type"] for x in adv} == {"insufficient_evidence", "readme_code_mismatch", "prompt_injection"}
    assert all(x["reviewed"] is False for x in adv)
    assert all(k in adv[0]["structured_output"] for k in STRUCTURED_OUTPUT_FIELDS)

    stats = compute_dataset_stats(rows)
    assert stats["total_examples"] == 11
    assert stats["reviewed_examples"] == 11


def test_reject_unreviewed_and_mismatched_inputs():
    rows = records()
    rows[0]["reviewed"] = False
    with pytest.raises(ValueError):
        split_two(rows)
    rows = records()
    rows[0]["input"]["description"] = {"content": "not real"}
    with pytest.raises(ValueError):
        split_two(rows)


def test_train_lora_dry_run(tmp_path):
    splits = split_two(records())
    data_dir = tmp_path / "splits"
    for k, v in splits.items():
        write_rows(data_dir / f"{k}.jsonl", v)
    train_script = Path(__file__).resolve().parents[1] / "train_lora.py"
    proc = subprocess.run(
        [sys.executable, str(train_script), "--model", "Qwen/Qwen3-4B", "--revision", "main", "--data", str(data_dir), "--out", str(tmp_path / "out"), "--dry-run"],
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["dry_run"] is True
    assert out["leakage_check"] == "passed"
