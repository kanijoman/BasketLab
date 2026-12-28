"""Whoever reads what FEB says of its players reads the rosters AND the pages of who is on none of them (#1412): the links of every source, the bio of Talent and of the scouting, and the images of the external competitions.

Every test has the same person first on a roster and then only on his page (``_to_pages``): the answer has to be the same. The games of FIBA and FEB are the real ones and the fixtures of the other tests.
"""
import json
import sys
from pathlib import Path

import mongomock
import pymongo
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import games  # noqa: E402
import run_identity_links  # noqa: E402
from src.external.team_images import external_source  # noqa: E402
from src.live_prep.package_scopes import open_sealed, scope_key  # noqa: E402
from src.market.link_run import settle  # noqa: E402
from src.market.person_bio import person_candidates  # noqa: E402
from src.market.roster_store import PlayerPages, merge_players, write_season  # noqa: E402
from tests.test_market_link_run import feb, ncaa  # noqa: E402
from tests.test_scouting_bio import _archive, _fiba_game, _player, _roster_row  # noqa: E402

LF2 = "L_F_-2_2025_2026_Liga_Regular_B"


def _to_pages(root, *seasons):
    """The people of the rosters of ``seasons`` (default: all), now only on their pages."""
    for path in sorted((root / "rosters").glob("*.json")):
        if not seasons or path.stem in seasons:
            merge_players(root / "players", path.stem, PlayerPages(json.loads(path.read_text(encoding="utf-8"))["rows"], set(), set()))
            path.unlink()


def _links(root, source, *more):
    assert run_identity_links.main(["--source", source, "--ext", str(root), *more]) == 0
    return json.loads((root / "links" / f"{source}.json").read_text(encoding="utf-8"))["links"]


def test_the_players_of_a_source_are_linked_to_who_only_has_a_page(tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [{**ncaa(7, "Silvia Gonzalez", 1), "country": "ESP"}], teams=["F:41"])
    before = _links(tmp_path, "ncaa")
    assert [(link["external"], link["feb"], link["status"]) for link in before] == [("ncaa:7", "feb:1", "linked")]
    _to_pages(tmp_path)
    assert _links(tmp_path, "ncaa") == before


def test_two_ids_of_one_person_are_joined_when_one_of_them_only_has_a_page(tmp_path):
    """The same full name and birth: with no page the old id had only the name of the boxes, and nothing joined it in another team and season."""
    for pid, season in ((3, "2023"), (1, "2024")):
        write_season(tmp_path / "rosters", season, [feb(pid, "SILVIA GONZALEZ NAVARRO", "2006-02-09", season=season)], teams=["1"])
    (tmp_path / "archive").mkdir()
    _to_pages(tmp_path, "2023")
    assert [(link["external"], link["feb"], link["method"]) for link in _links(tmp_path, "feb", "--archive", str(tmp_path / "archive"))] == [("feb:3", "feb:1", "name+birth")]


def test_the_id_that_stays_is_the_one_of_the_roster_and_not_the_one_of_a_page_regression(tmp_path):
    """Review of #1425: the season of a page is the one it was asked with, and it was taken for one more roster: the id of the person, with her address in Talent, changed to one that is in no team."""
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09")], teams=["1"])
    merge_players(tmp_path / "players", "2025", PlayerPages([feb(3, "SILVIA GONZALEZ NAVARRO", "2006-02-09", season="2025")], set(), set()))
    (tmp_path / "archive").mkdir()
    assert [(link["external"], link["feb"], link["method"]) for link in _links(tmp_path, "feb", "--archive", str(tmp_path / "archive"))] == [("feb:3", "feb:1", "name+birth")]


def test_a_decision_of_the_staff_on_who_only_has_a_page_is_not_an_orphan(tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09")], teams=["1"])
    _to_pages(tmp_path)
    review = {"external": "fiba:7", "feb": None, "status": "review", "method": "name", "name": "Silvia Gonzalez", "candidates": []}
    _, report = settle(tmp_path, "fiba", [review], [{"source": "fiba", "external": "fiba:7", "feb": "feb:1", "status": "linked", "reason": "revisado", "by": "staff"}])
    assert report["decisions"]["orphans"] == [] and [d["feb"] for d in report["decisions"]["applied"]] == ["feb:1"]


def test_the_scouting_and_the_images_know_the_person_by_his_page(tmp_path):
    game = _fiba_game()
    player = _player(game)
    root = _archive(tmp_path, game, [_roster_row(player, 170)])
    people, persons = person_candidates(root), external_source(root).persons
    assert {c["source"] for c in people["feb:777"]} == {"feb", "fiba"} and persons == {player["id"]: "feb:777"}
    _to_pages(root)
    assert person_candidates(root) == people and external_source(root).persons == persons


@pytest.fixture()
def feb_games(monkeypatch):
    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    from src.database import shared_handler as _shared

    _shared.shared_handler.cache_clear()
    db = _shared.shared_handler().connection.client["BASKETBALL"]
    docs = games.build_games()
    db[LF2].insert_many(docs)
    db["COLLECTION_META"].insert_one({"_id": LF2, "league": "FEB", "competition_label": "L.F.-2", "season_value": "2025", "season_label": "2025/2026", "group_label": "Liga Regular · B"})
    yield docs
    _shared.shared_handler.cache_clear()


def test_the_rows_of_talent_have_the_full_name_and_the_birth_of_the_page(tmp_path, monkeypatch, feb_games):
    """``--ext`` is the whole archive: there is no other folder to say."""
    import run_talent_data

    master = "a-master-secret-of-talent-for-the-tests"
    monkeypatch.setenv("TALENT_MASTER_KEY", master)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    team = feb_games[0]["BOXSCORE"]["TEAM"][0]
    one, other = (f"feb:{player['id']}" for player in team["PLAYER"][:2])
    said = {"team_id": str(team["id"]), "nationality": "ESPAÑA", "position": None, "dorsal": None, "height": None, "formacion": None, "season": "2025"}
    write_season(tmp_path / "ext" / "rosters", "2025", [{**said, "person_id": one, "name": "ANA PLANTILLA", "birth": "2001-02-03"}])
    merge_players(tmp_path / "ext" / "players", "2025", PlayerPages([{**said, "person_id": other, "name": "EVA PRUEBA UNO", "birth": "2004-02-01"}], {"feb:1"}, {("feb:2", "10")}))
    assert run_talent_data.main(["--out", str(tmp_path / "out"), "--collection", LF2, "--ext", str(tmp_path / "ext")]) == 0
    [entry] = json.loads((tmp_path / "out" / "index.json").read_text(encoding="utf-8"))["competitions"]
    envelope = json.loads((tmp_path / "out" / entry["file"]).read_text(encoding="utf-8"))
    rows = {row["person_id"]: row for row in json.loads(open_sealed(envelope, entry["wraps"], {w["scope"]: scope_key(master, w["scope"]) for w in entry["wraps"]}))["rows"]}
    assert (rows[one]["full_name"], rows[one]["birth"]) == ("ANA PLANTILLA", "2001-02-03")
    assert (rows[other]["full_name"], rows[other]["birth"], rows[other]["nationality"], rows[other]["bio_from"]) == ("EVA PRUEBA UNO", "2004-02-01", "ESPAÑA", {})
