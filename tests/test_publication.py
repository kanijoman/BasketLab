"""The helpers every publication shares (#1165): write a file only when it changed, read a manifest of the expected schema and remove the sealed files nothing references.

They were copied in the web data (``web_data``), the Talent data (``market.publish``) and the archive (``archive``, ``export``). The copies differed in small ways (two created the folder, two did
not; one tolerated a manifest that was not an object, the others raised): one function now, tested at its edges.
"""
import json
import os
import re
from pathlib import Path

import pytest

from src.local_data.publication import read_manifest, remove_unreferenced, write_if_changed

SRC = Path(__file__).resolve().parent.parent / "src"


class TestWriteIfChanged:
    def test_creates_the_folders_and_the_file(self, tmp_path):
        write_if_changed(tmp_path / "a" / "b" / "x.json", b"1")
        assert (tmp_path / "a" / "b" / "x.json").read_bytes() == b"1"

    def test_does_not_touch_a_file_with_the_same_bytes(self, tmp_path):
        path = tmp_path / "x.json"
        write_if_changed(path, b"same")
        os.utime(path, (1_000_000, 1_000_000))
        write_if_changed(path, b"same")
        assert path.stat().st_mtime == 1_000_000                          # a publication that changes nothing leaves no diff

    def test_rewrites_a_file_that_changed(self, tmp_path):
        path = tmp_path / "x.json"
        write_if_changed(path, b"old")
        write_if_changed(path, b"new")
        assert path.read_bytes() == b"new"


class TestReadManifest:
    def test_gives_the_manifest_of_the_schema(self, tmp_path):
        (tmp_path / "index.json").write_text(json.dumps({"schema": 3, "files": []}), encoding="utf-8")
        assert read_manifest(tmp_path / "index.json", 3) == {"schema": 3, "files": []}

    @pytest.mark.parametrize("content", [None, "", "{not json", "[1, 2]", "null", '{"schema": 2}', "{}"])
    def test_is_none_when_missing_unreadable_not_an_object_or_of_another_schema(self, tmp_path, content):
        path = tmp_path / "index.json"
        if content is not None:
            path.write_text(content, encoding="utf-8")
        assert read_manifest(path, 3) is None


class TestRemoveUnreferenced:
    def test_removes_only_the_sealed_files_of_the_folder_that_nothing_references(self, tmp_path):
        folder = tmp_path / "players"
        folder.mkdir()
        for name in ("kept.json", "gone.json"):
            (folder / name).write_text("{}", encoding="utf-8")
        (folder / "notes.txt").write_text("x", encoding="utf-8")          # not a sealed file: left alone
        (tmp_path / "other.json").write_text("{}", encoding="utf-8")      # another folder: left alone
        remove_unreferenced(tmp_path, "players/", {"players/kept.json"})
        assert sorted(p.name for p in folder.iterdir()) == ["kept.json", "notes.txt"]
        assert (tmp_path / "other.json").exists()

    def test_a_folder_that_does_not_exist_is_nothing_to_remove(self, tmp_path):
        remove_unreferenced(tmp_path, "nope/", set())


def test_no_module_keeps_its_own_copy_of_the_helpers():
    copies = [str(p.relative_to(SRC)) for p in SRC.rglob("*.py") if re.search(r"^def _write_if_changed\b", p.read_text(encoding="utf-8"), re.M)]
    assert copies == []
