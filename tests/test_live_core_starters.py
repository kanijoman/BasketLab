"""The five of the tip-off of a FINISHED game (#1215). Live, ``LiveGame`` only learns that a starter is on court when she first does something, so until then her quintet
has four and its seconds go to ``lineup_gap``. A finished game knows who started (FEB: ``inn`` of the box score; FBCYL: the moves), and ``LiveGame(starters=...)`` has them on
court from second 0. Live, nothing changes.
"""
from src.live_core.state import LiveGame
from src.pbp.game_events import game_events
from src.pbp.onoff_stats import tip_off_starters
from tests.builders import OWN, RIVAL, Match

OWN_FIVE, RIVAL_FIVE = ["a", "b", "c", "d", "e"], ["r1", "r2", "r3", "r4", "r5"]


def _a_starter_who_never_comes_off() -> Match:
    """«a» starts and plays the whole game without a substitution line: her first event is a basket at 1500 s (3rd quarter). The other four act in the first minute."""
    match = Match().lineup(RIVAL, RIVAL_FIVE)
    for i, pid in enumerate(OWN_FIVE[1:]):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    return match.score(OWN, 2, 1500, player="a").score(RIVAL, 2, 1510)


def _with_starters_flag(match: Match, five) -> dict:
    """The document of the match with the starters flag of FEB's box score (``inn`` = 1)."""
    doc = match.document()
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in five else "0"
    return doc


def _replayed(doc: dict, starters=None) -> dict:
    game = LiveGame([(OWN, OWN), (RIVAL, RIVAL)], {}, starters=starters)
    for event in sorted(game_events(doc, False), key=lambda e: (e.elapsed, e.num)):
        game.apply(event)
    return game.snapshot()


def test_a_starter_who_never_comes_off_is_on_court_from_the_tip_off_regression():
    """Her quintet is complete from second 0: no seconds lost to ``lineup_gap``, and she has the minutes and the +/- of the whole game."""
    doc = _with_starters_flag(_a_starter_who_never_comes_off(), OWN_FIVE)
    snap = _replayed(doc, tip_off_starters(doc, game_events(doc, False), is_fbcyl=False))
    assert snap["lineup_gap"][OWN] == 0
    [five] = [lu for lu in snap["lineups"][OWN] if sorted(lu["players"]) == OWN_FIVE]
    assert five["seconds"] == 1510 and five["pts_for"] == 10 and five["pts_against"] == 2
    assert snap["players"]["a"]["minutes"] == 1510 and snap["players"]["a"]["pm"] == 8


def test_live_without_starters_the_quintet_waits_for_her_first_action():
    """The live engine does not see the future: the same events without ``starters`` leave the four-player gap, as before."""
    snap = _replayed(_with_starters_flag(_a_starter_who_never_comes_off(), OWN_FIVE))
    assert snap["lineup_gap"][OWN] > 0


def test_a_box_without_the_flag_falls_back_to_who_appears_before_entering():
    """A FEB box with no ``inn``: the starters are the players whose first event is not an entry (the rule of ``fbcyl_starters``); who entered is not one."""
    match = Match().lineup(RIVAL, RIVAL_FIVE)
    for i, pid in enumerate(OWN_FIVE):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.substitution(OWN, "a", "f", at=300)
    doc = match.document()
    starters = tip_off_starters(doc, game_events(doc, False), is_fbcyl=False)
    assert {pid for pid, team in starters.items() if team == OWN} == set(OWN_FIVE)
    assert {pid for pid, team in starters.items() if team == RIVAL} == set(RIVAL_FIVE)          # entering at 0:00 of the 1st period is starting
    assert "f" not in starters


def test_the_starters_do_not_depend_on_the_order_of_the_events():
    doc = _with_starters_flag(_a_starter_who_never_comes_off(), [])
    events = game_events(doc, False)
    assert tip_off_starters(doc, list(reversed(events)), False) == tip_off_starters(doc, events, False)
