"""What ``run_talent_data`` brings from the external archive for the rows of FIBA and NCAA (#1330): their collections restored into the database of the run WITHOUT the games that do not reconcile
with their box (flagged ``_reliable: false`` in the archive, as ``publish_external`` does), and the ``linked`` links of every source that publishes rows."""
import json
import sys
from pathlib import Path

import mongomock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_helpers import new_mock_db  # noqa: E402
from ncaa_helpers import fixture  # noqa: E402
from src.external.ncaa_canonical import to_canonical  # noqa: E402
from src.external.ncaa_page import parse_summary  # noqa: E402
from src.local_data.archive import dump_archive  # noqa: E402
from src.market.external_rows import read_row_links, restore_external  # noqa: E402

SEC = "NCAA_D1_Men_2026_SEC"
ENTRY = {"league": "ncaa", "competition": "D1 Men", "season_value": "2026", "season_label": "2026/2027", "division": "D1", "gender": "M", "conference": "SEC", "ncaa": {"conference_id": "23"}}


def _archive(tmp_path, reliable=(True, False), source="ncaa", name=SEC):
    root = tmp_path / "archive-ext"
    db = new_mock_db("BASKETBALL")
    game = to_canonical(parse_summary(fixture("game_mens_401829197")), ENTRY, {})
    db[name].insert_many([{**game, "_id": f"{game['_id']}-{i}", "_reliable": ok} for i, ok in enumerate(reliable)])
    dump_archive(db, root / source, light=lambda n: False)
    return root


def test_only_the_games_that_reconcile_with_their_box_reach_the_rows(tmp_path):
    root = _archive(tmp_path)
    db = new_mock_db("BASKETBALL")
    assert restore_external(root, db) == [SEC] and db[SEC].count_documents({}) == 1 and db[SEC].find_one()["_reliable"] is True


def test_a_collection_with_no_reliable_game_and_a_source_without_archive_are_not_names(tmp_path):
    db = new_mock_db("BASKETBALL")
    assert restore_external(_archive(tmp_path, reliable=(False,)), db) == [] and restore_external(tmp_path / "nothing", db) == []


def test_restoring_twice_gives_the_same_names_and_games(tmp_path):
    root = _archive(tmp_path)
    db = new_mock_db("BASKETBALL")
    assert restore_external(root, db) == restore_external(root, db) == [SEC] and db[SEC].count_documents({}) == 1


def test_the_links_of_every_source_that_publishes_rows_are_read_together_and_a_missing_file_is_nobody(tmp_path):
    (tmp_path / "links").mkdir()
    for source, links in {"fbcyl": [{"external": "fbcyl:u1", "feb": "feb:1", "status": "linked"}], "ncaa": [{"external": "ncaa:7", "feb": "feb:2", "status": "linked"}, {"external": "ncaa:8", "feb": None, "status": "review"}]}.items():
        (tmp_path / "links" / f"{source}.json").write_text(json.dumps({"links": links}), encoding="utf-8")
    assert read_row_links(tmp_path) == {"fbcyl:u1": "feb:1", "ncaa:7": "feb:2"}          # fiba has no file yet; a review link links nobody


def test_the_entry_point_publishes_the_external_games_of_the_archive_with_their_links(tmp_path, monkeypatch):
    """``--ext`` is enough: the reliable games of NCAA and FIBA in the external archive are competitions, and a linked player says whom she is (#1330)."""
    import pymongo
    import run_talent_data
    from src.database import shared_handler as _shared
    from src.live_prep.package_scopes import open_sealed, scope_key

    root = _archive(tmp_path)
    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    _shared.shared_handler.cache_clear()
    monkeypatch.setenv("TALENT_MASTER_KEY", "a-master-secret-of-talent-for-the-tests")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    game = to_canonical(parse_summary(fixture("game_mens_401829197")), ENTRY, {})
    player = game["BOXSCORE"]["TEAM"][0]["PLAYER"][0]["id"]
    (root / "links").mkdir()
    (root / "links" / "ncaa.json").write_text(json.dumps({"links": [{"external": player, "feb": "feb:5", "status": "linked"}]}), encoding="utf-8")
    try:
        assert run_talent_data.main(["--out", str(tmp_path / "out"), "--ext", str(root)]) == 0
    finally:
        _shared.shared_handler.cache_clear()
    manifest = json.loads((tmp_path / "out" / "index.json").read_text(encoding="utf-8"))
    (entry,) = [e for e in manifest["competitions"] if e["league"] == "ncaa"]
    rows = json.loads(open_sealed(json.loads((tmp_path / "out" / entry["file"]).read_text(encoding="utf-8")), entry["wraps"], {w["scope"]: scope_key("a-master-secret-of-talent-for-the-tests", w["scope"]) for w in entry["wraps"]}))["rows"]
    assert next(r for r in rows if r["person_id"] == player)["linked_to"] == "feb:5" and entry["players"] == len(rows)
