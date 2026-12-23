"""The freshness of the data of Talent in its manifest (#1251): when the refresh of the archive last tried and when it last worked, as in ``web-data`` (#1147).

Talent publishes what the archive of FEB and FBCYL holds (and the external ones), so its data are as fresh as the last refresh that saved the archive; a publication that stopped running leaves the manifest with
the old dates, which the app reads as stale after a day and a half. Same ``sources`` entries as ``web-data`` (``archive_freshness``), no new contract of its own.
"""
import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_archive_freshness import NEWEST_FIRST  # noqa: E402
from test_market_publish import CHALLENGE, LF2, MASTER, _manifest, _publish, connection  # noqa: E402,F401  (fixtures)

from src.local_data import archive_freshness as module  # noqa: E402
from src.local_data.archive_freshness import freshness_from_runs  # noqa: E402
from src.market.contract import validate_talent_manifest  # noqa: E402


def test_the_manifest_says_how_fresh_the_archive_is_when_it_is_told(connection, tmp_path):
    sources = freshness_from_runs(NEWEST_FIRST)
    manifest = _publish(connection, tmp_path, sources=sources)
    validate_talent_manifest(manifest)
    assert [s["source"] for s in manifest["sources"]] == ["feb", "fbcyl"] and manifest["sources"][0]["ok"] is True
    assert _manifest(tmp_path)["sources"] == manifest["sources"]


@pytest.mark.parametrize("sources", [None, []])
def test_without_freshness_the_manifest_has_none_and_is_as_before(connection, tmp_path, sources):
    manifest = _publish(connection, tmp_path, sources=sources)
    assert "sources" not in manifest
    validate_talent_manifest(manifest)


def test_a_second_run_with_the_same_freshness_changes_no_byte_and_a_new_attempt_changes_only_the_manifest(connection, tmp_path):
    sources = freshness_from_runs(NEWEST_FIRST)
    _publish(connection, tmp_path, names=(LF2, CHALLENGE), sources=sources)
    before = {str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    _publish(connection, tmp_path, names=(LF2, CHALLENGE), sources=sources)
    assert {str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    _publish(connection, tmp_path, names=(LF2, CHALLENGE), sources=freshness_from_runs([{"status": "completed", "conclusion": "success", "updated_at": "2026-12-04T09:00:00Z", "event": "schedule"}]))
    after = {str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert {k for k in set(before) | set(after) if before.get(k) != after.get(k)} == {"index.json"}


def test_the_entry_point_reads_the_freshness_only_when_it_is_asked_to(connection, tmp_path, monkeypatch):
    import run_talent_data

    monkeypatch.setenv("TALENT_MASTER_KEY", "a-master-secret-of-talent-for-the-tests")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(module, "archive_freshness", lambda env=None, get=None: freshness_from_runs(NEWEST_FIRST))
    assert run_talent_data.main(["--out", str(tmp_path / "plain"), "--collection", LF2]) == 0
    assert "sources" not in json.loads((tmp_path / "plain" / "index.json").read_text(encoding="utf-8"))
    assert run_talent_data.main(["--out", str(tmp_path / "fresh"), "--collection", LF2, "--archive-freshness"]) == 0
    assert [s["source"] for s in json.loads((tmp_path / "fresh" / "index.json").read_text(encoding="utf-8"))["sources"]] == ["feb", "fbcyl"]


def test_the_workflow_reads_the_runs_of_the_refresh_with_its_token():
    wf = yaml.safe_load((Path(__file__).resolve().parents[1] / ".github" / "workflows" / "talent-data.yml").read_text(encoding="utf-8"))
    build = next(s for s in wf["jobs"]["publish"]["steps"] if "run_talent_data.py --out" in s.get("run", ""))
    assert "--archive-freshness" in build["run"] and build["env"]["GITHUB_TOKEN"] == "${{ github.token }}"
    assert wf["permissions"]["actions"] == "read"
