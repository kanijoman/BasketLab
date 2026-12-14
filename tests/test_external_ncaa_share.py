"""A game between two conferences is kept by the competition of EACH of them (#1354, replaces the single owner of 23/11/2026): the conference of the visitor must show the games its team played away from
home against other conferences (San Diego State's women, who had no home game against a team of another conference, were not in the Pac-12 at all).

The game is read once (a request) and copied from the competition that has it to the other one, with no new request: it also fills the games stored before. Real game (Washington State, WCC, at
Gonzaga, 401829197) with the conference of a team changed to make the game a cross-conference one.
"""
import copy

from db_helpers import new_mock_db
from ncaa_helpers import fixture

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.external.ncaa_share import share_between_conferences

MEN = {"NCAA_D1_Men_2026_WCC": {"gender": "M", "season_value": "2026", "ncaa": {"conference_id": "29"}},
       "NCAA_D1_Men_2026_ACC": {"gender": "M", "season_value": "2026", "ncaa": {"conference_id": "2"}},
       "NCAA_D1_Men_2026_SEC": {"gender": "M", "season_value": "2026", "ncaa": {"conference_id": "8"}},
       "NCAA_D1_Women_2026_WCC": {"gender": "F", "season_value": "2026", "ncaa": {"conference_id": "29"}},
       "NCAA_D1_Women_2026_ACC": {"gender": "F", "season_value": "2026", "ncaa": {"conference_id": "2"}}}
ENTRY = {"competition": "D1 Men", "season_value": "2026", "season_label": "2026/2027", "gender": "M"}


def game(away_conference="2"):
    doc = to_canonical(parse_summary(fixture("game_mens_401829197")), ENTRY, {})
    out = copy.deepcopy(doc)
    for team in out["HEADER"]["TEAM"]:
        if team["id"] == "ncaa:2250":
            team["conference_id"] = away_conference
    return {**out, "_reliable": True}


def test_the_visitor_conference_gets_the_game_its_team_played_away():
    db = new_mock_db("BASKETBALL")
    db["NCAA_D1_Men_2026_WCC"].insert_one(game("2"))                       # Gonzaga (visitor or home, whichever) shown in the ACC
    copied = share_between_conferences(db, MEN)
    assert copied == 1
    assert db["NCAA_D1_Men_2026_ACC"].find_one({"_id": "ncaa:401829197"}) is not None
    assert db["NCAA_D1_Men_2026_SEC"].count_documents({}) == 0             # a conference that did not play it gets nothing


def test_it_is_idempotent_and_the_copy_follows_the_owner_when_it_rewrites_the_game():
    db = new_mock_db("BASKETBALL")
    db["NCAA_D1_Men_2026_WCC"].insert_one(game("2"))
    share_between_conferences(db, MEN)
    assert share_between_conferences(db, MEN) == 0
    db["NCAA_D1_Men_2026_WCC"].replace_one({"_id": "ncaa:401829197"}, {**game("2"), "_reliable": False})
    assert share_between_conferences(db, MEN) == 1
    assert db["NCAA_D1_Men_2026_ACC"].find_one({"_id": "ncaa:401829197"})["_reliable"] is False


def test_a_copy_is_never_the_original_of_another_conference():
    db = new_mock_db("BASKETBALL")
    db["NCAA_D1_Men_2026_ACC"].insert_one({**game("2"), "_reliable": False})        # a stale copy of a game the WCC (its owner) does not have
    assert share_between_conferences(db, MEN) == 0
    assert db["NCAA_D1_Men_2026_WCC"].count_documents({}) == 0


def test_the_games_of_the_two_sexes_and_the_same_conference_are_not_mixed():
    db = new_mock_db("BASKETBALL")
    db["NCAA_D1_Men_2026_WCC"].insert_one(game("29"))                      # both teams of the WCC: nobody else
    assert share_between_conferences(db, MEN) == 0
    db["NCAA_D1_Men_2026_WCC"].replace_one({"_id": "ncaa:401829197"}, game("2"))
    share_between_conferences(db, MEN)
    assert db["NCAA_D1_Women_2026_ACC"].count_documents({}) == 0


def test_a_conference_with_no_competition_in_the_catalogue_is_skipped():
    db = new_mock_db("BASKETBALL")
    db["NCAA_D1_Men_2026_WCC"].insert_one(game("999"))                     # a conference that is not catalogued
    assert share_between_conferences(db, MEN) == 0


def test_a_team_that_is_not_division_i_brings_no_conference():
    db = new_mock_db("BASKETBALL")
    doc = game("2")
    next(t for t in doc["HEADER"]["TEAM"] if t["id"] == "ncaa:2250")["conference_id"] = None
    db["NCAA_D1_Men_2026_WCC"].insert_one(doc)
    assert share_between_conferences(db, MEN) == 0


def test_the_refresh_of_the_source_shares_the_games_it_read(tmp_path):
    import json
    from datetime import datetime, timezone

    from src.external import registry
    from src.external.ncaa_source import NcaaSource
    from src.external.refresh import refresh_source
    from src.services.competition_catalogue import load_catalogue

    class Client:
        def conferences(self, *_):
            return []

        def scoreboard(self, *_):
            return []

    path = tmp_path / "competitions.json"
    path.write_text(json.dumps({"competitions": [{"competition": "D1 Men", "season_label": "2026/2027", "season_value": "2026", "league": "ncaa", "division": "Top", "gender": "M",
                                                  "conference": c, "ncaa": {"conference_id": i}} for c, i in (("WCC", "29"), ("ACC", "2"))]}), encoding="utf-8")
    saved = dict(registry.SOURCES)
    try:
        registry.SOURCES.clear()
        registry.register(NcaaSource(Client(), today=lambda: datetime(2026, 12, 14).date()))
        db = new_mock_db("BASKETBALL")
        db["NCAA_D1_Men_2026_WCC"].insert_one(game("2"))
        status = refresh_source("ncaa", load_catalogue(path), db, tmp_path / "archive-ext", datetime(2026, 12, 14, tzinfo=timezone.utc))
    finally:
        registry.SOURCES.clear()
        registry.SOURCES.update(saved)
    assert status["ok"] is True and db["NCAA_D1_Men_2026_ACC"].count_documents({}) == 1
