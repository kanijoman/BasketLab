"""#1306: the engine knows an FBCYL player by her licence, not by the ``actorId`` of the match.

Bug: ``fbcyl_adapter`` named every player by her ``actorId``, which FBCYL changes from one match to the next (docs/DATA_FORMATS, #818). A season of a team in the package
had 99 «players» with ``games: 1`` (16 different names), so the package had no baseline of any player, and the ids of the live match were never the ones of the package.

The stable number is the licence: ``licenseId`` in the moves of ``msstats`` and ``playerIdExtern`` in the players of the streaming service (the same number: checked on the 22 players of
a real match).
"""
import copy
import gzip
import json
from pathlib import Path

from src.live_core.fbcyl_adapter import from_streaming, to_feb_document
from src.live_prep.game_sources import FBCYL
from src.live_prep.package_builder import SeasonAccumulator

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str):
    return json.load(gzip.open(FIXTURES / name, "rt", encoding="utf-8"))


def _another_match(game: dict, shift: int = 1_000_000) -> dict:
    """The same match played by the same people on another day: FBCYL gives every actor of the match a new ``actorId``."""
    other = copy.deepcopy(game)
    for move in other["moves"]:
        if move.get("actorId"):
            move["actorId"] += shift
    for team in other["stats"]["teams"]:
        for player in team["players"]:
            player["actorId"] += shift
            player["playerIdsInterns"] = [player["actorId"]]
        team["teamIdExtern"], team["teamIdIntern"] = team["teamIdExtern"], team["teamIdIntern"]
    other["uuid"] = "another-match"
    return other


def _player_ids(doc: dict) -> set:
    return {p["id"] for t in doc["BOXSCORE"]["TEAM"] for p in t["PLAYER"]}


def _licences(game: dict) -> dict:
    return {str(m["actorId"]): str(m["licenseId"]) for m in game["moves"] if m.get("actorId") and m.get("licenseId")}


def test_the_same_player_has_the_same_id_in_two_matches_and_it_is_her_licence():
    game = _load("fbcyl_game_ok.json.gz")
    first, second = to_feb_document(game), to_feb_document(_another_match(game))
    played = set(_licences(game).values())
    assert played and played <= _player_ids(first) and played <= _player_ids(second)
    assert {line["idPlayer"] for line in first["PLAYBYPLAY"]["LINES"] if line["idPlayer"]} == {line["idPlayer"] for line in second["PLAYBYPLAY"]["LINES"] if line["idPlayer"]}


def test_the_licence_of_a_foul_victim_and_the_id_of_the_licence_field_are_the_same_stable_id():
    doc = to_feb_document(_load("fbcyl_game_ok.json.gz"))
    ids = _player_ids(doc)
    lines = doc["PLAYBYPLAY"]["LINES"]
    assert all(line["idLicense"] == line["idPlayer"] for line in lines)
    assert {line["logParam4"] for line in lines if line.get("logParam4")} <= ids


def test_a_player_the_moves_never_name_keeps_the_id_of_the_match():
    game = _load("fbcyl_game_ok.json.gz")
    for move in game["moves"]:
        move.pop("licenseId", None)          # an old game stored without licences: nothing to translate to
    ids = _player_ids(to_feb_document(game))
    assert ids == {str(p["actorId"]) for t in game["stats"]["teams"] for p in t["players"]}


def test_the_stream_names_the_players_as_the_final_stats_do_so_the_live_match_finds_the_package():
    body = _load("fbcyl_streaming_20261107.json.gz")
    live = from_streaming(body["readings"][-1])
    final = to_feb_document({"uuid": None, "moves": body["msstats_moves"], "stats": body["msstats_stats"]})
    in_play = {line["idPlayer"] for line in final["PLAYBYPLAY"]["LINES"] if line["idPlayer"]}
    licences = {str(m["licenseId"]) for m in body["msstats_moves"] if m.get("actorId") and m.get("licenseId")}
    assert in_play == licences and in_play <= _player_ids(live) and in_play <= _player_ids(final)      # the licence of msstats is the playerIdExtern of the stream
    assert {line["idPlayer"] for line in live["PLAYBYPLAY"]["LINES"] if line["idPlayer"]} <= in_play


def test_a_season_of_matches_accumulates_each_player_once_regression():
    """The bug itself: two matches of the same players gave twice the players, each with one game."""
    game = _load("fbcyl_game_ok.json.gz")
    acc = SeasonAccumulator()
    for stored in (game, _another_match(game)):
        acc.add_game(FBCYL.adapt({"_id": "x", **stored}))
    for table in acc.players.values():
        assert max(len(p.minutes) for p in table.values()) == 2
        assert len(table) <= 14
