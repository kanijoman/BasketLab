"""A conference publishes only its members (#1136): the reports, lineups, rotations, assists and IN/OUT of the visitors of other conferences are not computed nor sealed.

A conference competition of NCAA keeps every game whose home team belongs to it, so the visitors are in its games (169 teams in the ACC for 18 members). Every team got its reports, and every
rival report was wrapped for every club of the competition: the index of the ACC was 3.6 MB, the lineups of the Big Ten 2.7 MB, and the browser threw the visitors away (``webdata/client.ts``).
With ``members`` (#1103) only the members are computed and the rival reports are wrapped for them; who may read what is still decided in #591. A competition without members is as before.
The games are real FEB games: the four teams ``101``-``104``, two of them «members».
"""
import json
import sys
from pathlib import Path

import mongomock
import pymongo
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import fbcyl_games  # noqa: E402
import games  # noqa: E402

from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.local_data.sections import section_payload  # noqa: E402
from src.local_data.web_data import publish_web_data  # noqa: E402

FEB, FBCYL = "L_F_-2_2025_2026_Liga_Regular_B", "FBCYL_1ª_FASE-GRUPO_A-1_2026_"
MASTER = "a-master-secret-for-the-tests"
MEMBERS = ["101", "102"]


@pytest.fixture()
def handler(monkeypatch):
    from src.database import shared_handler as _shared

    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    _shared.shared_handler.cache_clear()
    handler = _shared.shared_handler()
    db = handler.connection.client["BASKETBALL"]
    db[FEB].insert_many(games.build_games())
    db[FBCYL].insert_many(fbcyl_games.build_games())
    yield handler
    _shared.shared_handler.cache_clear()


@pytest.mark.parametrize("section", ["rotations", "lineups", "assist_connections"])
def test_the_teams_of_a_section_are_the_members_only(handler, section):
    db = handler.connection.client["BASKETBALL"]
    every = section_payload(section, handler, db, FEB)
    members = section_payload(section, handler, db, FEB, members=MEMBERS)
    assert {t["team_id"] for t in every["teams"]} == {"101", "102", "103", "104"}
    assert {t["team_id"] for t in members["teams"]} == set(MEMBERS)
    assert [t for t in every["teams"] if t["team_id"] in MEMBERS] == members["teams"], "the members' own figures do not change"


def test_in_out_analyses_the_players_of_the_members_only(handler):
    from src.database.aggregation import AggregationPipelineBuilder

    db = handler.connection.client["BASKETBALL"]
    team_of = {str(r["player_id"]): str(r["team_id"]) for r in db[FEB].aggregate(AggregationPipelineBuilder.build_season_player_rows_pipeline())}
    every = section_payload("inout", handler, db, FEB)
    members = section_payload("inout", handler, db, FEB, members=MEMBERS)
    assert {p["player_id"] for p in members["players"]} == {p for p, t in team_of.items() if t in MEMBERS}
    assert [p for p in every["players"] if team_of[p["player_id"]] in MEMBERS] == members["players"]


def test_without_members_nothing_changes_fbcyl_neither(handler):
    db = handler.connection.client["BASKETBALL"]
    assert section_payload("rotations", handler, db, FBCYL, members=None) == section_payload("rotations", handler, db, FBCYL)


def _index(out, manifest, name):
    return json.loads((out / next(e for e in manifest["reports"] if e["collection"] == name)["file"]).read_text(encoding="utf-8"))


def test_the_reports_are_the_members_and_a_rival_report_is_wrapped_for_the_members(handler, tmp_path):
    manifest = publish_web_data(handler, tmp_path, ScopedSealer(MASTER, open_access=False), [FEB, FBCYL], members={FEB: MEMBERS})
    index = _index(tmp_path, manifest, FEB)
    assert {r["team_id"] for r in index["reports"]} == set(MEMBERS)
    rival = next(r for r in index["reports"] if r["mode"] == "rival")
    assert {w["scope"] for w in rival["wraps"]} == {f"competicion:{FEB}", "club:101", "club:102"}
    assert {r["team_id"] for r in _index(tmp_path, manifest, FBCYL)["reports"]} == {"34001", "34002", "34003", "34004"}, "a competition without members: every team"


def test_the_runner_of_the_sections_gets_the_members_of_each_competition(handler, tmp_path):
    """The sections are computed in other processes (``parallel_sections.in_processes``): what they are not told, they cannot leave out."""
    told = []

    def runner(tasks, members=None):
        told.append(members)
        db = handler.connection.client["BASKETBALL"]
        for name, section in tasks:
            yield (name, section), section_payload(section, handler, db, name, members=(members or {}).get(name)), 0.1

    manifest = publish_web_data(handler, tmp_path, ScopedSealer(MASTER), [FEB, FBCYL], members={FEB: MEMBERS}, sections_runner=runner)
    assert told == [{FEB: MEMBERS}]
    lineups = next(e for e in manifest["lineups"] if e["collection"] == FEB)
    assert lineups["games"] == len(MEMBERS)                                        # rotations and lineups count their teams


def test_an_empty_list_of_members_is_no_filter_like_the_rows_entry_says(handler, tmp_path):
    """Review of #1246: ``[]`` computed no team while the fingerprint (and the rows entry, which leaves ``members`` out) took it as no filter; a publication with ``[]`` after one without
    would reuse the files of every team. Both mean the same now: every team."""
    every = publish_web_data(handler, tmp_path / "every", ScopedSealer(MASTER), [FEB])
    empty = publish_web_data(handler, tmp_path / "empty", ScopedSealer(MASTER), [FEB], members={FEB: []})
    assert [(e["collection"], e["sha256"]) for e in empty["lineups"]] == [(e["collection"], e["sha256"]) for e in every["lineups"]]
    assert {r["team_id"] for r in _index(tmp_path / "empty", empty, FEB)["reports"]} == {"101", "102", "103", "104"}
