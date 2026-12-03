"""The refresh of the archive asks FEB for less and writes less (#1144, #1145, F3 of #1109).

A game of the last days was downloaded again on EVERY refresh (a weekend game ~20 times); the matches were fetched one by one, four requests each; and every run serialised and compressed every
collection of the archive. Now a stored game is looked at again at most once per half-day slot (decision of 03/12/2026: 12 h), the games to download are fetched by a small pool, and the
save writes only the collections the run touched.
"""
import sys
import threading
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_helpers import new_mock_db  # noqa: E402
from test_feb_recheck import COLLECTION, ENTRY, NOW, _game, _Handler, _scraper, _seed, _stored, repo  # noqa: E402,F401  (fixtures)

from src.local_data import archive  # noqa: E402
from src.local_data.archive import dump_archive, load_archive  # noqa: E402
from src.services import refresh_state  # noqa: E402
from src.services.competition_refresh import RefreshEntry, touched_collections  # noqa: E402
from src.services.feb_match_ingest import FETCH_WORKERS, scrape_feb_collection  # noqa: E402


def _ingest(repo, downloads, now=NOW, scraper=None, **entry):
    handler = _Handler(repo[0])
    return scrape_feb_collection(handler, RefreshEntry(**ENTRY, recheck_days=3, **entry), scraper or _scraper(downloads), now=now)


# ------------------------------------------------------------------------------------------------ #1145: a game is looked at again at most once per slot
@pytest.mark.parametrize("now, slot", [(datetime(2026, 10, 29, 0, 0), "2026-10-29a"), (datetime(2026, 10, 29, 11, 59), "2026-10-29a"),
                                      (datetime(2026, 10, 29, 12, 0), "2026-10-29p"), (datetime(2026, 10, 29, 23, 59), "2026-10-29p")])
def test_the_slot_is_half_a_day(now, slot):
    assert refresh_state.slot_of(now) == slot


def test_a_game_of_the_last_days_is_downloaded_again_once_per_slot_not_on_every_refresh_1145(repo):
    _seed(repo, "1", _game("28-10-2026 - 20:30"))
    first = _ingest(repo, {"1": _game("28-10-2026 - 20:30")})
    assert first["rechecked"] == 1
    scraper = _scraper({"1": _game("28-10-2026 - 20:30", points="99")})
    again = _ingest(repo, {}, now=datetime(2026, 10, 29, 20, 0), scraper=scraper)       # the same slot, hours later: nothing to ask
    assert scraper.fetch_boxscore.call_count == 0 and again["rechecked"] == 0 and again["skipped"] == 1
    assert _stored(repo, "1")["BOXSCORE"]["TEAM"][0]["TOTAL"]["pts"] == "70"
    scraper = _scraper({"1": _game("28-10-2026 - 20:30", points="99")})
    later = _ingest(repo, {}, now=datetime(2026, 10, 30, 0, 5), scraper=scraper)        # the next slot: asked again, and a correction comes in
    assert scraper.fetch_boxscore.call_count == 1 and later["corrected"] == 1 and _stored(repo, "1")["BOXSCORE"]["TEAM"][0]["TOTAL"]["pts"] == "99"


def test_the_marks_are_kept_in_the_refresh_state_in_slots_and_old_ones_go(repo):
    _seed(repo, "1", _game("28-10-2026 - 20:30"))
    _ingest(repo, {"1": _game("28-10-2026 - 20:30")})
    state = refresh_state.load_state(_Handler(repo[0]), COLLECTION)
    assert state["rechecked"] == {"1": "2026-10-29p"}
    refresh_state.record_recheck(state, "2", datetime(2026, 11, 20, 8, 0))
    assert state["rechecked"] == {"2": "2026-11-20a"}                                  # a mark of more than a week ago is of no use: it leaves


def test_a_game_that_fails_to_download_is_not_marked_so_the_next_refresh_asks_again_1145(repo):
    _seed(repo, "1", _game("28-10-2026 - 20:30"))
    _ingest(repo, {"1": None})
    scraper = _scraper({"1": _game("28-10-2026 - 20:30", points="80")})
    job = _ingest(repo, {}, now=datetime(2026, 10, 29, 12, 30), scraper=scraper)      # the same slot as the failed one
    assert job["corrected"] == 1


def test_a_new_game_is_downloaded_whatever_the_slot_1145(repo):
    scraper = _scraper({"7": _game("29-10-2026 - 10:00")})
    job = _ingest(repo, {}, scraper=scraper)
    assert scraper.fetch_boxscore.call_count == 1 and job["stored"] == 1


# ------------------------------------------------------------------------------------------------ #1145: the matches are fetched by a small pool, stored in order
def test_the_matches_to_download_are_fetched_at_the_same_time_by_a_small_pool_1145(repo):
    codes = [str(i) for i in range(1, FETCH_WORKERS + 1)]
    together = threading.Barrier(FETCH_WORKERS, timeout=5)

    def fetch(code, session):
        together.wait()                                           # only completes if FETCH_WORKERS fetches are in flight at once
        return _game("29-10-2026 - 10:00")

    scraper = _scraper({c: None for c in codes})
    scraper.fetch_boxscore.side_effect = fetch
    job = _ingest(repo, {}, scraper=scraper)
    assert job["stored"] == len(codes) and job["errors"] == [] and repo[1][COLLECTION].count_documents({}) == len(codes)


def test_a_failing_fetch_is_that_matchs_error_only_and_the_rest_is_stored_in_order_1145(repo):
    def fetch(code, session):
        if code == "2":
            raise RuntimeError("boom")
        return _game("29-10-2026 - 10:00")

    scraper = _scraper({c: None for c in ("1", "2", "3")})
    scraper.fetch_boxscore.side_effect = fetch
    job = _ingest(repo, {}, scraper=scraper)
    assert job["stored"] == 2 and job["errors"] == ["Match 2: boom"] and job["done"] == 3
    assert sorted(d["_id"] for d in repo[1][COLLECTION].find({})) == [1, 3]


def test_the_pool_does_not_fetch_what_is_stored_outside_the_window_or_marked_1145(repo):
    _seed(repo, "1", _game("10-10-2026 - 20:30"))
    scraper = _scraper({c: None for c in ("1", "2")})
    scraper.fetch_boxscore.side_effect = lambda code, session: _game("29-10-2026 - 10:00")
    _ingest(repo, {}, scraper=scraper)
    assert [c.args[0] for c in scraper.fetch_boxscore.call_args_list] == ["2"]


def test_the_token_cache_is_safe_for_the_pool_1145():
    from src.scraper.token_manager import TokenManager

    manager, errors = TokenManager(), []
    manager._fetch_token_from_page = lambda code, session: f"t{code}"

    def work(i):
        try:
            for n in range(200):
                assert manager.get_token(str(n % 50), None) == f"t{n % 50}"
                manager.invalidate_token(str(n % 50))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(FETCH_WORKERS)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []


# ------------------------------------------------------------------------------------------------ #1144: only what the run touched is written
NAMES = ["PRIMERA_FEB_2024_2025_Liga_Regular_Unico", "PRIMERA_FEB_2025_2026_Liga_Regular_Unico", "PRIMERA_FEB_2026_2027_Liga_Regular_Unico"]


def _arch_game(n, **extra):
    return {"_id": n, "HEADER": {"starttime": "01-10-2026 - 18:00"}, "PLAYBYPLAY": {"LINES": [{"n": i} for i in range(5)]}, "DERIVED": {"v": 6}, **extra}


@pytest.fixture()
def restored(tmp_path):
    """A refresh: a complete archive restored into the database of the run."""
    source = new_mock_db("source")
    for name in NAMES:
        source[name].insert_many([_arch_game(2), _arch_game(1)])
    source["COLLECTION_META"].insert_one({"_id": NAMES[2], "league": "FEB"})
    dump_archive(source, tmp_path / "archive")
    db = new_mock_db("run")
    load_archive(tmp_path / "archive", db)
    return db, tmp_path / "archive"


def _tree(path):
    return {p.name: p.read_bytes() for p in sorted(path.glob("*")) if p.is_file()}


def test_the_save_serialises_only_the_touched_collections_and_writes_what_a_full_dump_would_1144(restored, monkeypatch):
    db, out = restored
    db[NAMES[2]].insert_one(_arch_game(3))
    db["COLLECTION_META"].update_one({"_id": NAMES[2]}, {"$set": {"refresh": {"checked": "2026-12-03"}}})        # the state of a collection the run only checked
    serialised = []
    real = archive._lines
    monkeypatch.setattr(archive, "_lines", lambda collection, *a, **k: (serialised.append(collection.name), real(collection, *a, **k))[1])
    selective = dump_archive(db, out, touched=[NAMES[2]], allow_shrink=False)
    assert serialised == [NAMES[2]]
    after = _tree(out)
    assert dump_archive(db, out) == selective and _tree(out) == after                      # exactly the files and the manifest of a complete dump


def test_a_collection_the_archive_does_not_have_yet_is_written_even_if_nobody_said_so_1144(restored):
    db, out = restored
    db["PRIMERA_FEB_2027_2028_Liga_Regular_Unico"].insert_many([_arch_game(1)])
    manifest = dump_archive(db, out, touched=[], allow_shrink=False)
    assert "PRIMERA_FEB_2027_2028_Liga_Regular_Unico" in {c["name"] for c in manifest["collections"]}


def test_a_collection_that_leaves_the_working_set_is_written_light_even_if_untouched_1144(restored):
    db, out = restored
    db["PRIMERA_FEB_2027_2028_Liga_Regular_Unico"].insert_many([_arch_game(1)])            # 2025_2026 is out of the two newest seasons now: it is light
    manifest = dump_archive(db, out, touched=[], allow_shrink=False)
    by = {c["name"]: c for c in manifest["collections"]}
    assert by[NAMES[1]]["light"] is True and by[NAMES[2]]["light"] is False and by["PRIMERA_FEB_2027_2028_Liga_Regular_Unico"]["light"] is False
    assert dump_archive(db, out) == manifest


def test_a_collection_that_is_gone_from_the_database_leaves_the_archive_and_the_shrink_check_still_holds_1144(restored):
    db, out = restored
    db.drop_collection(NAMES[0])
    with pytest.raises(ValueError, match="no longer in the database"):
        dump_archive(db, out, touched=[], allow_shrink=False)
    assert NAMES[0] not in {c["name"] for c in dump_archive(db, out, touched=[]).get("collections", [])}


def test_the_entry_point_dumps_only_what_the_file_says_and_everything_without_it_1144(restored, tmp_path, monkeypatch):
    import json

    import run_archive

    db, out = restored
    monkeypatch.setattr("pymongo.MongoClient", lambda *a, **k: {"BASKETBALL": db})
    monkeypatch.setenv("MONGODB_CONNECTION_STRING", "mongodb://x")
    touched = tmp_path / "touched.json"
    touched.write_text(json.dumps({"collections": [NAMES[2]]}), encoding="utf-8")
    db[NAMES[2]].insert_one(_arch_game(3))
    db[NAMES[0]].insert_one(_arch_game(9))                                                 # changed but not said: a selective save does not see it
    assert run_archive.main(["dump", "--out", str(out), "--no-shrink", "--touched", str(touched)]) == 0
    assert {c["name"]: c["games"] for c in json.loads((out / "archive.json").read_text(encoding="utf-8"))["collections"]}[NAMES[0]] == 2
    assert run_archive.main(["dump", "--out", str(out), "--no-shrink", "--touched", str(tmp_path / "missing.json")]) == 0       # no file: everything
    assert {c["name"]: c["games"] for c in json.loads((out / "archive.json").read_text(encoding="utf-8"))["collections"]}[NAMES[0]] == 3


# ------------------------------------------------------------------------------------------------ #1144: who says what was touched
def test_the_refresh_says_which_collections_it_stored_or_corrected_games_in_1144():
    report = [{"collection": "A", "job": {"collection": "A", "stored": 2, "corrected": 0}}, {"collection": "B", "job": {"collection": "B", "stored": 0, "corrected": 1}},
              {"collection": "C", "job": {"collection": "C", "stored": 0, "corrected": 0}}, {"collection": "D", "closed": True, "job": None}, {"collection": "E", "fatal": "x", "job": None}]
    assert touched_collections(report) == ["A", "B"]


def test_the_backfill_adds_the_collections_it_updated_to_the_same_file_1144(tmp_path):
    import json

    from src.services.derived_backfill import write_touched

    path = tmp_path / "touched.json"
    write_touched(path, ["B"])
    write_touched(path, ["A", "B"])
    assert json.loads(path.read_text(encoding="utf-8")) == {"collections": ["A", "B"]}


def test_the_workflow_tells_the_save_what_the_scrape_and_the_backfill_touched_1144():
    import yaml

    wf = yaml.safe_load((Path(__file__).resolve().parents[1] / ".github" / "workflows" / "archive-refresh.yml").read_text(encoding="utf-8"))
    steps = {s.get("name", ""): s.get("run", "") for s in wf["jobs"]["refresh"]["steps"]}
    assert "--touched touched.json" in steps["Scrape the new games"] and "--touched touched.json" in steps["Fill DERIVED in the games"]
    assert "run_archive.py dump --out archive --no-shrink --touched touched.json" in steps["Save the archive"]
