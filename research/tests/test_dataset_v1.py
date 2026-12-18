import hashlib
import json
import sys
from pathlib import Path

import pytest

RESEARCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RESEARCH))
from prepare_dataset import validate_partition
from train_lora import encode_example


def load(name):
    return [json.loads(line) for line in (RESEARCH / "dataset_v1" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]


def test_v1_provenance_splits_and_artifact_hashes():
    root = RESEARCH / "dataset_v1"
    stats = json.loads((root / "dataset_stats.json").read_text(encoding="utf-8"))
    splits = {name: load(name) for name in ("train", "validation", "test")}
    validate_partition(splits, strict=True)
    assert sum(map(len, splits.values())) == stats["total"]
    assert any(row["task_type"] == "schema_erd" for row in splits["test"])
    assert all("local-study" not in row["repository"] for rows in splits.values() for row in rows)
    assert len(load("legacy_review_ledger")) == 339
    for name in splits:
        assert stats["splits"][name]["sha256"] == hashlib.sha256((root / f"{name}.jsonl").read_bytes()).hexdigest()


def test_strict_rejects_shared_secondary_evidence():
    train = load("train")[0]
    test = load("test")[0]
    bad = {**test, "evidence": [test["evidence"][0], train["evidence"][1]]}
    with pytest.raises(ValueError, match="leakage"):
        validate_partition({"train": [train], "test": [bad]}, strict=True)


def test_mask_only_supervises_final_assistant():
    class Tokenizer:
        def apply_chat_template(self, messages, tokenize, add_generation_prompt, return_dict):
            prefix = [10, 11, 12]
            return prefix if add_generation_prompt else prefix + [13, 14]

    encoded = encode_example(load("train")[0], Tokenizer())
    assert encoded["labels"] == [-100, -100, -100, 13, 14]


def test_notebook_cells_are_valid_python():
    for platform in ("Colab", "Kaggle"):
        notebook = json.loads((RESEARCH / f"Archaeologist_Training_{platform}.ipynb").read_text(encoding="utf-8"))
        cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
        assert len(cells) == 16
        for index, cell in enumerate(cells, 1):
            compile("".join(cell["source"]), f"{platform}-cell-{index}", "exec")


def test_erd_scorer_requires_the_complete_correct_relation():
    from evaluate_training import erd_relation_accuracy

    expected = [["post", "author_id", "user", "id"]]
    assert erd_relation_accuracy('{"relations":[["post","author_id","user","id"]]}', expected) == 1
    assert erd_relation_accuracy('{"relations":[["post","author_id","user","wrong"]]}', expected) == 0
    assert erd_relation_accuracy("not JSON", expected) == 0


def test_resume_skips_incomplete_newer_checkpoint(tmp_path):
    from train_lora import latest_complete_checkpoint

    saved = tmp_path / "checkpoint-2"
    saved.mkdir()
    (tmp_path / "checkpoint-4").mkdir()
    for name in ("adapter_model.safetensors", "adapter_config.json", "trainer_state.json",
                 "optimizer.pt", "scheduler.pt"):
        (saved / name).write_bytes(b"nonempty")
    assert latest_complete_checkpoint(tmp_path) == saved
