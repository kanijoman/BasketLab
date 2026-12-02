"""A FBCYL game whose periods are not of ten minutes (minibasket: ``stats.periodDurationList`` of 6), #1185.

There is no real minibasket game in the archive yet (``fixtures/weird_games/index.json`` lists it as pending), so the fixture is the REAL game of ``fbcyl_game_ok`` with its clock told the way a
shorter game would tell it: every move keeps its place and its remaining time is the same share of its period (a period of 6 minutes instead of 10). A game that is only played with a shorter clock
must say the same as the original: the same possessions, the same fouls, the same order of events, 24 minutes instead of 40. ``parse_moves`` placed the moves on a clock of 10-minute periods whatever
the game said, so a minibasket game ended at 24 minutes in ``game_minutes`` and past 40 for its events.
"""
import copy
import gzip
import json
from pathlib import Path

import pytest

from src.live_core.events_fbcyl import parse_moves
from src.pbp.game_events import game_events
from src.pbp.game_possessions import team_game_possessions

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fbcyl_game_ok.json.gz"
MINUTES = 6


@pytest.fixture(scope="module")
def full():
    return json.loads(gzip.decompress(FIXTURE.read_bytes()))


def shortened(game, minutes=MINUTES):
    """The same game with periods of ``minutes``: the remaining time of each move is scaled (rounded to the second, which keeps the order: it never goes up), the periods say their length."""
    doc = copy.deepcopy(game)
    doc["stats"]["periodDurationList"] = [minutes] * 4
    for move in doc["moves"]:
        if move.get("min") is not None or move.get("sec") is not None:
            left = round((int(move.get("min") or 0) * 60 + int(move.get("sec") or 0)) * minutes / 10)
            move["min"], move["sec"] = divmod(left, 60)
    return doc


@pytest.fixture(scope="module")
def mini(full):
    return shortened(full)


def test_the_events_of_a_game_of_six_minute_periods_are_inside_its_24_minutes(mini):
    events = game_events(mini, True)
    regulation = [e for e in events if e.period <= 4]
    assert regulation and max(e.elapsed for e in regulation) <= 4 * MINUTES * 60 and min(e.elapsed for e in events) >= 0
    for period in (1, 2, 3, 4):
        here = [e for e in regulation if e.period == period]
        assert min(e.elapsed for e in here) >= (period - 1) * MINUTES * 60 and max(e.elapsed for e in here) <= period * MINUTES * 60


def test_a_game_with_a_shorter_clock_has_the_same_events_in_the_same_order(full, mini):
    original = [(e.num, e.kind, e.team_id, e.player_id, e.period) for e in sorted(game_events(full, True), key=lambda e: (e.elapsed, e.num))]
    shorter = [(e.num, e.kind, e.team_id, e.player_id, e.period) for e in sorted(game_events(mini, True), key=lambda e: (e.elapsed, e.num))]
    assert shorter == original


def test_the_possessions_of_a_game_do_not_depend_on_the_length_of_its_periods(full, mini):
    one, other = team_game_possessions(full), team_game_possessions(mini)
    for team in one:
        for key in ("possessions", "possessions_pbp", "possessions_source", "quality_level", "unknown_pts_pct"):
            assert other[team][key] == one[team][key], key
        assert (one[team]["game_minutes"], other[team]["game_minutes"]) == (40, 24)


def test_the_court_time_of_the_quintets_is_the_length_of_the_game(full, mini):
    """What ON/OFF credits to the quintets of a team adds up to what the game lasted (the clock of the moves is what gives the seconds): 40 minutes, and 24 for the same game in periods of 6."""
    from src.pbp.onoff_stats import game_onoff

    def played(game):
        web = game_onoff(game, True)
        return {team: sum(five["seconds"] for five in fives.values()) for team, fives in web.fives.items()}

    assert set(played(full).values()) == {2400}
    assert set(played(mini).values()) == {1440}


def test_a_period_of_the_game_that_the_list_leaves_out_is_ten_minutes_as_before(full):
    """Without ``periodDurationList`` (an old game) or with an incomplete one the game keeps playing four quarters of ten."""
    for lengths in ([], [6, 6]):
        doc = copy.deepcopy(full)
        doc["stats"]["periodDurationList"] = lengths
        assert max(e.elapsed for e in parse_moves(doc["moves"]) if e.period <= 4) <= 2400
        assert team_game_possessions(doc)[next(iter(team_game_possessions(full)))]["game_minutes"] == 40
