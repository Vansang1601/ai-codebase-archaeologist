import hashlib
import json
from pathlib import Path

from evaluate_training import structured_labels
from prepare_dataset import read_rows, validate_partition

ROOT = Path(__file__).resolve().parents[1]


def test_partitions_preserve_pilot_and_v2_hashes():
    old = ROOT / "dataset_v1"
    new = ROOT / "dataset_v2"
    stats = json.loads((new / "dataset_stats.json").read_text(encoding="utf-8"))
    splits = {}
    for name in ("train", "validation", "test"):
        path = new / f"{name}.jsonl"
        splits[name] = read_rows(path)
        assert splits[name][:stats["splits"][name]["count"]] == splits[name]
        original = read_rows(old / path.name)
        assert splits[name][:len(original)] == original
        assert hashlib.sha256(path.read_bytes()).hexdigest() == stats["splits"][name]["sha256"]
    validate_partition(splits, strict=True)
    assert sum(map(len, splits.values())) == stats["total"]
    assert len({row["repository"] for row in splits["train"]}) >= 3
    historical = next(row for row in splits["train"] if row["task_type"] == "code_repair")
    assert historical["runtime_verification"]["before_exit"] == 17
    assert historical["runtime_verification"]["after_exit"] == 0


def test_set_metrics_and_full_notebook():
    assert structured_labels('{"tasks":["api"]}', "tasks", ["api"]) == (1.0, 1)
    assert structured_labels('{"tasks":["api","locate"]}', "tasks", ["api"]) == (2 / 3, 0)
    assert structured_labels("bad format", "tasks", ["api"]) == (0.0, 0)
    notebook = json.loads((ROOT / "Archaeologist_Full_Training_Kaggle.ipynb").read_text(encoding="utf-8"))
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(cells) == 16
    for index, cell in enumerate(cells, 1):
        compile("".join(cell["source"]), f"kaggle-v2-cell-{index}", "exec")
