"""The IN/OUT the web publishes comes from ``game_onoff`` (#1215): the court model and the box of the live engine, the exact possessions of the tracker.

Before, ``InOutStatsCalculator`` had its own court model and counted twice the actions at the edge of a stint: in game 2536901 the ON +/- of four players was not the official
one of the box score (2111842: 8 instead of 10), and the ratings used the box estimate of the possessions.
"""
import gzip
import json
from pathlib import Path

import pytest

from src.pbp.game_possessions import analyse_game
from src.services.inout_service import enrich_stat_block
from tests.inout_repo_corpus import FBCYL_COLLECTION, _fake_repo, fbcyl_game, fbcyl_players

FEB_COLLECTION = "LF_CHALLENGE_2026_2027_Liga_Regular_Único"
GAME = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "onoff" / "feb_2536901.json.gz").read_bytes()))
PLAYED = {str(p["id"]): (str(team["id"]), int(p["pllss"])) for team in GAME["BOXSCORE"]["TEAM"] for p in team["PLAYER"] if str(p.get("min") or "0") != "0"}


def _feb(ids):
    player_doc = {"BOXSCORE": {"TEAM": [{"id": t["id"], "PLAYER": [{"id": p["id"]} for p in t["PLAYER"]]} for t in GAME["BOXSCORE"]["TEAM"]]}}
    return _fake_repo([GAME], FEB_COLLECTION, player_doc).get_players_in_out_stats(FEB_COLLECTION, ids)


def test_the_on_court_plus_minus_of_every_player_is_the_official_one_regression():
    results = _feb(list(PLAYED))
    assert {pid: r["in"]["points_for"] - r["in"]["points_against"] for pid, r in results.items()} == {pid: pm for pid, (_, pm) in PLAYED.items()}


def test_on_and_off_carry_the_exact_possessions_of_the_tracker():
    analysis = analyse_game(GAME)
    pid, (team, _) = next(iter(PLAYED.items()))
    result = _feb([pid])[pid]
    counted = sum(1 for p in analysis.possessions if p.team_id == team and p.counted)
    assert result["in"]["possessions"] + result["out"]["possessions"] == counted
    block = enrich_stat_block(dict(result["in"]))
    assert block["offensive_rating"] == round(result["in"]["points_for"] / result["in"]["possessions"] * 100, 2)
    assert block["defensive_rating"] == round(result["in"]["points_against"] / result["in"]["opp_possessions"] * 100, 2)


def test_a_block_without_exact_possessions_still_estimates_them():
    """A block summed by an older publication has no ``opp_possessions``: the estimate of the box, as before."""
    block = enrich_stat_block({"points_for": 50, "fga_2": 30, "fga_3": 10, "fta": 10, "tov": 10, "orb": 5, "opp_fga_2": 30, "opp_fga_3": 10, "opp_fta": 10, "opp_tov": 10})
    assert block["possessions"] == round(40 - 5 + 10 + 0.44 * 10, 1)


@pytest.mark.parametrize("player", fbcyl_players(fbcyl_game()), ids=lambda p: p["uuid"][:8])
def test_fbcyl_on_plus_off_is_the_team_for_every_player_by_uuid(player):
    game = fbcyl_game()
    result = _fake_repo([game], FBCYL_COLLECTION).get_players_in_out_stats(FBCYL_COLLECTION, [player["uuid"]])[player["uuid"]]
    team = next(t for t in game["stats"]["teams"] if any(p["uuid"] == player["uuid"] for p in t["players"]))
    assert result["in"]["points_for"] + result["out"]["points_for"] == team["data"]["score"]
    assert result["in"]["possessions"] + result["out"]["possessions"] > 0


def test_one_player_is_the_same_as_in_the_pass_for_all():
    pid = next(iter(PLAYED))
    player_doc = {"BOXSCORE": {"TEAM": [{"id": t["id"], "PLAYER": [{"id": p["id"]} for p in t["PLAYER"]]} for t in GAME["BOXSCORE"]["TEAM"]]}}
    one = _fake_repo([GAME], FEB_COLLECTION, player_doc).get_player_in_out_stats(FEB_COLLECTION, pid)
    assert one == _feb([pid])[pid]


def _project(doc, projection):
    """What MongoDB returns for an inclusion projection of dotted paths (arrays are walked element by element)."""
    def keep(value, parts):
        if isinstance(value, list):
            return [keep(v, parts) for v in value if isinstance(v, (dict, list))]
        if not parts:
            return value
        out = {}
        head, rest = parts[0], parts[1:]
        if isinstance(value, dict) and head in value:
            out[head] = keep(value[head], rest)
        return out

    def merge(a, b):
        if isinstance(a, dict) and isinstance(b, dict):
            return {k: merge(a[k], b[k]) if k in a and k in b else (a[k] if k in a else b[k]) for k in {**a, **b}}
        if isinstance(a, list) and isinstance(b, list):
            return [merge(x, y) for x, y in zip(a, b)]
        return b
    result = {}
    for path in projection:
        result = merge(result, keep(doc, path.split(".")))
    return result


def test_the_games_read_from_mongo_carry_what_the_replay_needs_regression():
    """The projection of the IN/OUT games was cut for the old calculator and dropped ``inn``: the starters then came from the moves, and a bench player whose entry FEB did
    not write would start the game, six on court from the tip-off. The replay of the projected game is the one of the whole game."""
    from src.database.repository_games import _FEB_PBP_PROJECTION
    from src.pbp.onoff_stats import game_onoff
    from tests.builders import OWN, RIVAL, Match

    match = Match().lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"])
    for i, pid in enumerate(["a", "b", "c", "d", "e"]):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.exit(OWN, "e", at=300)                                                      # FEB wrote her exit and lost the entry of «f»
    match.score(OWN, 2, 310, player="f").score(RIVAL, 2, 400)
    doc = match.document()
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in ("a", "b", "c", "d", "e", "r1", "r2", "r3", "r4", "r5") else "0"
    whole, projected = game_onoff(doc, False), game_onoff(_project(doc, _FEB_PBP_PROJECTION), False)
    assert projected.gap == whole.gap and projected.fives == whole.fives
    assert whole.gap[OWN]["seconds"] == 10                                           # only the seconds with four, between her exit and the first action of «f»
