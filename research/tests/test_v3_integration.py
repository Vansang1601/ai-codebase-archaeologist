import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from build_dataset_v3 import discover_spans
from integrate_model import import_adapter, inspect_adapter
from prepare_dataset import read_rows, validate_partition

ROOT = Path(__file__).resolve().parents[1]


def test_v3_preserves_all_v2_partitions_and_checksums():
    v3 = ROOT / "dataset_v3"
    stats = json.loads((v3 / "dataset_stats.json").read_text(encoding="utf-8"))
    splits = {}
    for name in ("train", "validation", "test"):
        target = v3 / f"{name}.jsonl"
        original = read_rows(ROOT / "dataset_v2" / target.name)
        splits[name] = read_rows(target)
        assert splits[name][:len(original)] == original
        assert hashlib.sha256(target.read_bytes()).hexdigest() == stats["splits"][name]["sha256"]
    assert stats["total"] == sum(map(len, splits.values()))
    validate_partition(splits, strict=True)
    assert all(row.get("status") != "pending_review" for rows in splits.values() for row in rows)


def test_candidate_parser_uses_ast_for_decorated_python():
    assert list(discover_spans("demo.py", ("@decorator", "def work():", "    return 1"))) == [(1, 3, "work")]


def test_adapter_import_never_publishes_an_incomplete_archive(tmp_path):
    archive = tmp_path / "export.zip"
    target = tmp_path / "installed"
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("working/adapter/SHA256.json", "{}")
        bundle.writestr("working/adapter/run-config.json", "{}")
        bundle.writestr("working/adapter/../../traversal.txt", "ignored")
    with pytest.raises(ValueError, match="incomplete"):
        import_adapter(archive, target)
    assert not target.exists()
    assert not (tmp_path / "traversal.txt").exists()


def test_adapter_inspection_requires_real_export_manifest(tmp_path):
    with pytest.raises(FileNotFoundError):
        inspect_adapter(tmp_path)
