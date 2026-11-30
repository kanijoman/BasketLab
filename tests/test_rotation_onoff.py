"""The rotations read who was on court from the court model of the live engine (#1216), as the lineups and the IN/OUT do (#1215): the starters of the box from the tip-off
and the entries FEB did not write. Before, ``LineupExtractor`` and ``parse_substitutions`` did not see a starter who played without a substitution line.
"""
from unittest.mock import MagicMock

from src.services.rotation_service import RotationService
from tests.builders import OWN, RIVAL, Match

OWN_FIVE, RIVAL_FIVE = ["a", "b", "c", "d", "e"], ["r1", "r2", "r3", "r4", "r5"]


def _with_box(match: Match, minutes: dict) -> dict:
    """The FEB document of the match with what the box gives: the starters (``inn``) and the minutes of every player (seconds, as FEB writes them)."""
    doc = match.document()
    doc["HEADER"]["starttime"] = "01-11-2026 - 18:00"
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in OWN_FIVE + RIVAL_FIVE else "0"
            player["min"] = str(minutes.get(player["id"], 0))
    return doc


def _analysis(doc: dict) -> dict:
    db = MagicMock()
    db.get_games_for_team.return_value = [doc]
    return RotationService(db).get_rotation_analysis("LF_TEST_2026", OWN, "Own", min_games_pct=0, min_avg_min=0)


def _player(result: dict, pid: str) -> dict:
    return next(p for p in result["players"] + result["marginal_players"] if p["player_id"] == pid)


def test_a_starter_who_never_comes_off_is_a_starter_of_the_rotation_regression():
    """«a» starts and plays the whole game without a substitution line (her first play is in the 3rd quarter): she is one of the starters of the game."""
    match = Match().lineup(RIVAL, RIVAL_FIVE)
    for i, pid in enumerate(OWN_FIVE[1:]):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.score(OWN, 2, 1500, player="a").score(RIVAL, 2, 2400)
    result = _analysis(_with_box(match, {pid: 2400 for pid in OWN_FIVE}))
    assert sorted(result["starting_five_ids"]) == OWN_FIVE
    assert _player(result, "a")["starter_games"] == 1 and _player(result, "a")["total_pbp_stints"] == 1


def test_a_player_whose_entry_was_lost_has_her_stint_and_her_substitution():
    """«e» goes out at 600 s and FEB lost the entry of «f», who plays from 610 s: «f» has one stint, and the game has the substitutions of both moments."""
    match = Match().lineup(RIVAL, RIVAL_FIVE)
    for i, pid in enumerate(OWN_FIVE):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.exit(OWN, "e", at=600).score(OWN, 2, 610, player="f").score(RIVAL, 2, 2400)
    result = _analysis(_with_box(match, {**{pid: 2400 for pid in OWN_FIVE[:4]}, "e": 600, "f": 1790}))
    assert _player(result, "f")["total_pbp_stints"] == 1 and _player(result, "f")["starter_games"] == 0
    assert result["total_individual_substitutions"] == 2
