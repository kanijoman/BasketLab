"""The cleaning of the store of images (#1275): what no publication uses any more leaves ``web-media`` after a grace period.

The indexes (``index/<writer>.json``, ``media_store``) say what the last run of each publication used. A file of ``m/`` that none of them names is a candidate: it is only deleted when it has been
unreferenced for ``GRACE_DAYS`` (a publication pushes its images before its data, and a page that is already open may still read data that names an image the new index has dropped). The state of the
count (``index/gc.json``: the day each candidate was first seen) travels in the branch. Guards: with no index at all nothing is deleted (it would be all of it) and an index that cannot be read stops the
cleaning. ``tests/test_web_media_workflows.py`` has the workflow: it never runs beside a publication and replaces the branch with ONE commit only with a lease.
"""
import json
from datetime import date, timedelta

import pytest

from src.local_data.media_gc import GRACE_DAYS, MediaGcError, collect

TODAY = date(2026, 12, 11)


def _store(tmp_path, files, indexes):
    """A store with ``files`` in ``m/`` (name -> bytes) and ``indexes`` (writer -> the files its last run used)."""
    (tmp_path / "m").mkdir(parents=True)
    for name, data in files.items():
        (tmp_path / "m" / name).write_bytes(data)
    (tmp_path / "index").mkdir()
    for writer, used in indexes.items():
        images = {f"https://source/{name}": {"media": f"m/{name}", "size": 1, "sha": "x", "type": "jpeg"} for name in used}
        (tmp_path / "index" / f"{writer}.json").write_text(json.dumps({"format": 1, "writer": writer, "images": images}), encoding="utf-8")
    return tmp_path


def _present(root):
    return sorted(p.name for p in (root / "m").iterdir())


def _state(root):
    return json.loads((root / "index" / "gc.json").read_text(encoding="utf-8"))["first_unreferenced"]


class TestWhatIsKept:
    def test_a_file_named_by_any_index_stays_whoever_names_it(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "b.bin": b"2", "c.bin": b"3"}, {"web-data": ["a.bin"], "talent-data": ["b.bin", "a.bin"], "web-data-ext": []})
        report = collect(root, TODAY)
        assert _present(root) == ["a.bin", "b.bin", "c.bin"] and report["deleted"] == 0 and report["candidates"] == 1      # c.bin is a candidate: it waits

    def test_the_first_time_a_file_is_unreferenced_it_is_only_noted(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"22"}, {"web-data": ["a.bin"]})
        collect(root, TODAY)
        assert _state(root) == {"old.bin": TODAY.isoformat()} and _present(root) == ["a.bin", "old.bin"]

    def test_it_is_deleted_after_the_grace_period_and_not_before(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"22"}, {"web-data": ["a.bin"]})
        collect(root, TODAY)
        collect(root, TODAY + timedelta(days=GRACE_DAYS - 1))
        assert "old.bin" in _present(root)
        report = collect(root, TODAY + timedelta(days=GRACE_DAYS))
        assert _present(root) == ["a.bin"] and (report["deleted"], report["freed_bytes"]) == (1, 2) and _state(root) == {}

    def test_a_file_that_is_named_again_starts_its_wait_over(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "x.bin": b"2"}, {"web-data": ["a.bin"]})
        collect(root, TODAY)
        _store_index = {"web-data": ["a.bin", "x.bin"]}
        for writer, used in _store_index.items():                                    # a publication used it again
            images = {f"https://source/{n}": {"media": f"m/{n}", "size": 1, "sha": "x", "type": "jpeg"} for n in used}
            (root / "index" / f"{writer}.json").write_text(json.dumps({"format": 1, "writer": writer, "images": images}), encoding="utf-8")
        collect(root, TODAY + timedelta(days=3))
        assert _state(root) == {}
        (root / "index" / "web-data.json").write_text(json.dumps({"format": 1, "writer": "web-data", "images": {}}), encoding="utf-8")
        collect(root, TODAY + timedelta(days=GRACE_DAYS + 3))                        # unreferenced again: it counts from today, it is not deleted for the old days
        assert _present(root) == ["a.bin", "x.bin"]

    def test_only_m_is_cleaned_the_rest_of_the_branch_stays(self, tmp_path):
        root = _store(tmp_path, {"old.bin": b"1"}, {"web-data": []})
        (root / "frontend").mkdir()
        (root / "frontend" / "vercel.json").write_text("{}", encoding="utf-8")
        collect(root, TODAY)
        collect(root, TODAY + timedelta(days=GRACE_DAYS))
        assert (root / "frontend" / "vercel.json").is_file() and (root / "index" / "web-data.json").is_file()


class TestTheGuards:
    def test_without_any_index_it_deletes_nothing_and_says_why(self, tmp_path):
        (tmp_path / "m").mkdir()
        (tmp_path / "m" / "a.bin").write_bytes(b"1")
        with pytest.raises(MediaGcError, match="no index"):
            collect(tmp_path, TODAY + timedelta(days=100))
        assert _present(tmp_path) == ["a.bin"]

    def test_an_index_that_cannot_be_read_stops_it_whole(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"2"}, {"web-data": ["a.bin"]})
        (root / "index" / "talent-data.json").write_text("{not json", encoding="utf-8")
        with pytest.raises(MediaGcError, match="talent-data"):
            collect(root, TODAY + timedelta(days=100))
        assert _present(root) == ["a.bin", "old.bin"]

    def test_a_file_the_index_names_but_is_missing_is_not_an_error(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1"}, {"web-data": ["a.bin", "gone.bin"]})
        assert collect(root, TODAY)["deleted"] == 0

    def test_the_same_day_again_changes_nothing(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"2"}, {"web-data": ["a.bin"]})
        collect(root, TODAY)
        first = (root / "index" / "gc.json").read_bytes()
        collect(root, TODAY)
        assert (root / "index" / "gc.json").read_bytes() == first


class TestAStateThatCannotBeRead:
    """Review of #1288: a ``gc.json`` with an entry that is not a date must not stop the cleaning for ever (it stopped with a traceback and code 1): that entry starts its wait again."""

    @pytest.mark.parametrize("state", [{"old.bin": "ayer"}, {"old.bin": None}, {"old.bin": 20261204}, "not a dict", ["old.bin"]])
    def test_an_entry_that_is_not_a_date_starts_its_wait_again_and_the_rest_goes_on(self, tmp_path, state):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"2"}, {"web-data": ["a.bin"]})
        (root / "index" / "gc.json").write_text(json.dumps({"format": 1, "first_unreferenced": state}), encoding="utf-8")
        report = collect(root, TODAY + timedelta(days=100))
        assert report["deleted"] == 0 and _state(root) == {"old.bin": (TODAY + timedelta(days=100)).isoformat()} and _present(root) == ["a.bin", "old.bin"]

    def test_a_valid_entry_next_to_a_bad_one_keeps_its_count(self, tmp_path):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"22", "bad.bin": b"3"}, {"web-data": ["a.bin"]})
        (root / "index" / "gc.json").write_text(json.dumps({"format": 1, "first_unreferenced": {"old.bin": TODAY.isoformat(), "bad.bin": "ayer"}}), encoding="utf-8")
        report = collect(root, TODAY + timedelta(days=GRACE_DAYS))
        assert _present(root) == ["a.bin", "bad.bin"] and report["deleted"] == 1


class TestTheEntryPoint:
    """``run_media_gc.py``: what the workflow runs. Exit code 2 when it is not safe (nothing deleted)."""

    @pytest.fixture()
    def cli(self):
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import run_media_gc
        return run_media_gc

    def test_it_cleans_the_folder_and_says_what_it_did(self, cli, tmp_path, capsys):
        root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"22"}, {"web-data": ["a.bin"]})
        assert cli.main(["--media", str(root), "--today", "2026-12-11"]) == 0
        assert cli.main(["--media", str(root), "--today", "2026-12-18"]) == 0
        out = capsys.readouterr().out
        assert "deleted=0" in out and "deleted=1" in out and "freed_bytes=2" in out and _present(root) == ["a.bin"]

    def test_it_stops_with_code_2_when_it_is_not_safe(self, cli, tmp_path, capsys):
        (tmp_path / "m").mkdir()
        (tmp_path / "m" / "a.bin").write_bytes(b"1")
        assert cli.main(["--media", str(tmp_path), "--today", "2027-01-01"]) == 2
        assert "no index" in capsys.readouterr().err and _present(tmp_path) == ["a.bin"]


def test_the_state_of_the_cleaning_does_not_confuse_the_store_that_reads_the_indexes_of_all_the_writers(tmp_path):
    """``MediaStore`` reads every ``index/*.json`` to reuse what another writer downloaded: the count of the cleaning is in the same folder and names no image."""
    from src.local_data.media_store import MediaStore

    root = _store(tmp_path, {"a.bin": b"1", "old.bin": b"2"}, {"web-data": ["a.bin"]})
    collect(root, TODAY)
    assert (root / "index" / "gc.json").is_file()
    assert set(MediaStore(root, "master-for-the-test", "talent-data").known) == {"https://source/a.bin"}
