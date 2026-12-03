"""The freshness of the archive of FEB and FBCYL in the manifest of ``web-data`` (#1147): when the refresh last tried and when it last worked.

Only the external sources said it (``web-data-ext``, #884). The refresh of the archive (``archive-refresh.yml``) is one workflow run for FEB and FBCYL, so its runs are the truth: the last one that finished
(success or failure; a cancelled one or one of a pull request says nothing) is the last attempt and the last that succeeded is the last good data. The publication reads them from the GitHub API with its own
token; if they cannot be had it publishes no freshness (the web then says nothing, as for any source it does not know).
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.local_data.archive_freshness import archive_freshness, fetch_runs, freshness_from_runs  # noqa: E402
from src.local_data.contract import validate_manifest  # noqa: E402


def run(conclusion, at, event="schedule", status="completed"):
    return {"status": status, "conclusion": conclusion, "updated_at": at, "event": event}


NEWEST_FIRST = [run("success", "2026-12-03T13:41:10Z"), run("failure", "2026-12-03T05:40:02Z"), run("success", "2026-12-02T21:39:30Z")]


def test_the_last_run_is_the_attempt_and_the_last_that_worked_is_the_data():
    feb, fbcyl = freshness_from_runs(NEWEST_FIRST)
    assert feb == {"source": "feb", "state": "ok", "ok": True, "last_ok": "2026-12-03T13:41:10Z", "finished": "2026-12-03T13:41:10Z"}
    assert fbcyl == {**feb, "source": "fbcyl"}                                    # the same run refreshes both


def test_a_failed_last_run_keeps_the_date_of_the_last_one_that_worked():
    feb, _ = freshness_from_runs([run("failure", "2026-12-03T13:41:10Z"), run("success", "2026-12-02T21:39:30Z")])
    assert (feb["state"], feb["ok"], feb["last_ok"], feb["finished"]) == ("failed", False, "2026-12-02T21:39:30Z", "2026-12-03T13:41:10Z")


def test_without_a_good_run_there_is_no_date_of_good_data():
    feb, _ = freshness_from_runs([run("failure", "2026-12-03T13:41:10Z")])
    assert feb["ok"] is False and "last_ok" not in feb


@pytest.mark.parametrize("runs", [[], [run("cancelled", "2026-12-03T13:41:10Z")], [run("success", "2026-12-03T13:41:10Z", event="pull_request")], [run(None, "2026-12-03T13:41:10Z", status="in_progress")]])
def test_runs_that_say_nothing_give_no_freshness(runs):
    assert freshness_from_runs(runs) == []


def test_a_cancelled_run_or_one_of_a_pull_request_between_two_good_ones_changes_nothing():
    runs = [run("cancelled", "2026-12-03T14:00:00Z"), run("success", "2026-12-03T13:41:10Z", event="pull_request"), *NEWEST_FIRST]
    assert freshness_from_runs(runs) == freshness_from_runs(NEWEST_FIRST)


def test_the_runs_may_come_in_any_order():
    assert freshness_from_runs(list(reversed(NEWEST_FIRST))) == freshness_from_runs(NEWEST_FIRST)


class Answer:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(str(self.status_code))

    def json(self):
        return self.body


def test_the_runs_are_asked_of_the_archive_workflow_with_the_token_of_the_publication():
    asked = {}

    def get(url, headers=None, params=None, timeout=None):
        asked.update(url=url, headers=headers, params=params)
        return Answer({"workflow_runs": NEWEST_FIRST})

    assert fetch_runs("owner/BasketLab", "tok", get=get) == NEWEST_FIRST
    assert asked["url"].endswith("/repos/owner/BasketLab/actions/workflows/archive-refresh.yml/runs") and asked["headers"]["Authorization"] == "Bearer tok"
    assert asked["params"]["status"] == "completed" and asked["params"]["page"] == 1


@pytest.mark.parametrize("env", [{}, {"GITHUB_TOKEN": "tok"}, {"GITHUB_REPOSITORY": "o/r"}])
def test_without_the_token_or_the_repository_nothing_is_asked_and_nothing_is_published(env):
    asked = []                                                                  # checked outside of ``archive_freshness``, which absorbs the errors of its own
    assert archive_freshness(env, get=lambda *a, **k: asked.append(a)) == []
    assert asked == []


def test_the_pages_are_read_until_the_last_good_run_is_found_1147():
    """Review of #1250: thirty runs of one page, all failed, hid the last good one and with it the date of the data."""
    pages = {1: [run("failure", f"2026-12-03T{h:02d}:00:00Z") for h in range(23, 0, -1)] + [run("failure", "2026-12-02T23:00:00Z")] * 7,
             2: [run("failure", "2026-12-02T12:00:00Z"), run("success", "2026-12-01T21:39:30Z")], 3: [run("success", "2026-11-30T21:39:30Z")]}
    asked = []

    def get(url, headers=None, params=None, timeout=None):
        asked.append(params["page"])
        return Answer({"workflow_runs": pages.get(params["page"], [])})

    feb, _ = freshness_from_runs(fetch_runs("o/r", "tok", get=get))
    assert asked == [1, 2] and feb["last_ok"] == "2026-12-01T21:39:30Z" and feb["ok"] is False          # it stops when it has both: no third page
    asked.clear()
    assert fetch_runs("o/r", "tok", get=lambda *a, **k: Answer({"workflow_runs": []}) if asked.append(1) is None else None) == [] and len(asked) == 1       # the end of the history ends it


def test_a_failure_of_the_api_publishes_no_freshness_and_breaks_nothing():
    def get(*a, **k):
        return Answer({}, status=403)

    assert archive_freshness({"GITHUB_TOKEN": "tok", "GITHUB_REPOSITORY": "o/r"}, get=get) == []
    assert archive_freshness({"GITHUB_TOKEN": "tok", "GITHUB_REPOSITORY": "o/r"}, get=lambda *a, **k: Answer({"workflow_runs": "not a list"})) == []


def test_the_freshness_of_feb_and_fbcyl_satisfies_the_contract_of_the_manifest():
    entries = freshness_from_runs(NEWEST_FIRST)
    manifest = {"schema": 1, "v": 2, "sources": entries, "rows": [], "reports": []}
    from src.local_data.contract import SCHEMA

    manifest["schema"] = SCHEMA
    validate_manifest(manifest)
    assert json.dumps(entries)


def test_the_publication_puts_it_in_the_manifest_and_the_entry_point_reads_it_only_when_asked(tmp_path, monkeypatch):
    import mongomock
    import pymongo

    import games
    import run_web_data

    from src.database import shared_handler as _shared
    from src.local_data import archive_freshness as module

    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    _shared.shared_handler.cache_clear()
    _shared.shared_handler().connection.client["BASKETBALL"]["L_F_-2_2025_2026_Liga_Regular_B"].insert_many(games.build_games())
    monkeypatch.setenv("PACKAGE_MASTER_KEY", "a-master-secret-for-the-tests")
    monkeypatch.setattr(module, "archive_freshness", lambda env=None, get=None: freshness_from_runs(NEWEST_FIRST))
    flags = ["--no-images", "--no-calendar", "--no-scouting"]
    assert run_web_data.main(["--out", str(tmp_path / "plain"), *flags]) == 0
    assert "sources" not in json.loads((tmp_path / "plain" / "index.json").read_text(encoding="utf-8"))
    assert run_web_data.main(["--out", str(tmp_path / "fresh"), "--archive-freshness", *flags]) == 0
    manifest = json.loads((tmp_path / "fresh" / "index.json").read_text(encoding="utf-8"))
    assert [s["source"] for s in manifest["sources"]] == ["feb", "fbcyl"] and manifest["sources"][0]["ok"] is True
    _shared.shared_handler.cache_clear()


def test_the_publication_reads_the_runs_of_the_refresh_with_its_token_1147():
    import yaml

    wf = yaml.safe_load((Path(__file__).resolve().parents[1] / ".github" / "workflows" / "web-data.yml").read_text(encoding="utf-8"))
    build = next(s for s in wf["jobs"]["publish"]["steps"] if s.get("name") == "Build the artifacts")
    assert "--archive-freshness" in build["run"] and build["env"]["GITHUB_TOKEN"] == "${{ github.token }}"
    assert wf["permissions"]["actions"] == "read"                                  # the runs of another workflow of the repository
