from io import BytesIO
from zipfile import ZipFile

import pytest

from worker.source_archive import extract_archive


def archive_with(entries):
    blob = BytesIO()
    with ZipFile(blob, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    blob.seek(0)
    return ZipFile(blob)


def test_zip_keeps_source_and_schema_and_excludes_dependencies(tmp_path):
    with archive_with({"project/src/app.py": "def run(): pass\n", "project/schema/01.sql": "CREATE TABLE a(id int);",
                       "project/node_modules/pkg/index.js": "ignored", "project/.env": "excluded"}) as archive:
        assert extract_archive(archive, tmp_path / "work") == 2
    assert (tmp_path / "work/src/app.py").is_file()
    assert (tmp_path / "work/schema/01.sql").is_file()
    assert not (tmp_path / "work/node_modules").exists()
    assert not (tmp_path / "work/.env").exists()


def test_zip_rejects_parent_path_before_extraction(tmp_path):
    with archive_with({"src/app.py": "valid", "../outside.py": "outside"}) as archive:
        with pytest.raises(ValueError, match="Unsafe ZIP entry"):
            extract_archive(archive, tmp_path / "work")
    assert not (tmp_path / "work").exists()


def test_zip_filters_heavy_media_and_node_modules_and_keeps_php_source(tmp_path):
    with archive_with({
        "HaneulKorean/Controllers/LessonController.php": "<?php\nclass LessonController { public function index() {} }\n",
        "HaneulKorean/node_modules/big-pkg/bundle.js": "x" * 2048,
        "HaneulKorean/assets/audio/lesson1.mp3": b"\x00\x01\x02" * 2048,
    }) as archive:
        assert extract_archive(archive, tmp_path / "work") == 1
    assert (tmp_path / "work/Controllers/LessonController.php").is_file()
    assert not (tmp_path / "work/node_modules").exists()
    assert not (tmp_path / "work/assets").exists()
