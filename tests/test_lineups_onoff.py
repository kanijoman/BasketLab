"""The lineups ("Combinaciones") the web publishes come from ``game_onoff`` (#1215): the court model and the box of the live engine, the exact possessions of the tracker.

Before, ``LineupStatsCalculator`` sampled the court every 5 s with the court model of ``parse_substitutions``: a starter who played the whole game without a substitution line
was never on court (her quintet did not exist), the actions at the edge of a stint counted twice, and one possession figure (the mean of both box estimates) gave ORtg and DRtg.
"""
import gzip
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.database.repository import BasketballRepository
from src.local_data.lineups_export import COLUMNS
from src.pbp.onoff_stats import game_onoff
from tests.builders import OWN, RIVAL, Match

FIXTURES = Path(__file__).parent / "fixtures"
GAME = json.loads(gzip.decompress((FIXTURES / "onoff" / "feb_2536901.json.gz").read_bytes()))
OWN_FIVE = ["a", "b", "c", "d", "e"]


def _lineups(game, team, size, fbcyl=False):
    return {tuple(sorted(key, key=str)): stats for key, stats, _ in BasketballRepository(MagicMock()).iter_game_lineups(game, team, size, fbcyl)}


def test_a_starter_who_never_comes_off_has_her_quintet_regression():
    """«a» starts and plays the whole game without a substitution line (her first event is a basket in the 3rd quarter): her five played every second of the game."""
    match = Match().lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"])
    for i, pid in enumerate(OWN_FIVE[1:]):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.score(OWN, 2, 1500, player="a").score(RIVAL, 2, 1510)
    doc = match.document()
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in OWN_FIVE else "0"
    five = _lineups(doc, OWN, 5)[tuple(OWN_FIVE)]
    assert five["minutes"] == round(1510 / 60, 1) and five["points_for"] == 10 and five["points_against"] == 2


def test_the_ratings_of_a_lineup_use_the_real_possessions_of_each_side():
    onoff = game_onoff(GAME, False)
    for team in onoff.team_ids:
        published = _lineups(GAME, team, 5)
        for key, bucket in onoff.fives[team].items():
            row = published[tuple(sorted(key, key=str))]
            assert (row["possessions"], row["opp_possessions"]) == (bucket["possessions"], bucket["opp_possessions"])
            if bucket["opp_possessions"]:
                assert row["drtg"] == round(bucket["points_against"] / bucket["opp_possessions"] * 100, 1)


def test_the_quintets_of_a_game_add_up_to_its_score():
    for team in game_onoff(GAME, False).team_ids:
        score = next(int(t["TOTAL"]["pts"]) for t in GAME["BOXSCORE"]["TEAM"] if str(t["id"]) == team)
        assert sum(row["points_for"] for row in _lineups(GAME, team, 5).values()) == score


def test_fbcyl_lineups_are_keyed_by_the_licence_that_lasts_from_game_to_game():
    """The ``actorId`` of the moves changes from game to game; a lineup of several games needs the ``licenseId``, as before."""
    game = json.loads(gzip.decompress((FIXTURES / "fbcyl_game_ok.json.gz").read_bytes()))
    licences = {str(m["licenseId"]) for m in game["moves"] if m.get("licenseId")}
    team = str(game["stats"]["teams"][0]["teamIdExtern"])
    rows = _lineups(game, team, 5, fbcyl=True)
    assert rows and all(set(key) <= licences for key in rows)


def test_the_merge_of_games_rates_the_defence_over_the_rival_possessions():
    repo = BasketballRepository(MagicMock())
    total = {"points_for": 50, "points_against": 40, "possessions": 50, "opp_possessions": 40, "minutes": 10, "games_played": 1, "segments_count": 1}
    repo._merge_lineup_stats(total, {"points_for": 50, "points_against": 60, "possessions": 50, "opp_possessions": 60, "minutes": 10, "games_played": 1, "segments_count": 1})
    assert (total["opp_possessions"], total["ortg"], total["drtg"]) == (100, 100.0, 100.0)


def test_the_published_row_carries_the_rival_possessions_of_each_lineup():
    """The rows of the export, read by the names of ``columns`` as the browser does: every five of the real game carries its rival possessions (appended after ``pf``)."""
    from src.local_data.lineups_export import _row

    onoff = game_onoff(GAME, False)
    for team in onoff.team_ids:
        for size, key, stats, _ in BasketballRepository(MagicMock()).iter_game_lineup_sizes(GAME, team, (5,), False):
            row = dict(zip(COLUMNS, _row(0, stats)))
            assert (row["possessions"], row["opp_possessions"]) == (onoff.fives[team][tuple(sorted(key))]["possessions"], onoff.fives[team][tuple(sorted(key))]["opp_possessions"])
    assert COLUMNS.index("opp_possessions") > COLUMNS.index("pf")                     # appended: a publication from before keeps its positions


def test_the_games_the_export_reads_carry_the_starters_regression():
    """The export reads the games with its own projection: without ``inn`` a bench player whose entry FEB lost would start the game (six on court from the tip-off)."""
    from src.local_data.lineups_export import _FEB_PROJECTION
    from tests.test_inout_onoff import _project

    match = Match().lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"])
    for i, pid in enumerate(OWN_FIVE):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.exit(OWN, "e", at=300).score(OWN, 2, 310, player="f").score(RIVAL, 2, 400)
    doc = match.document()
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in OWN_FIVE + ["r1", "r2", "r3", "r4", "r5"] else "0"
    assert _lineups(_project(doc, _FEB_PROJECTION), OWN, 5) == _lineups(doc, OWN, 5)


def _only_defends(points):
    """A game where the five with «f» comes in for one rival possession, which the rival ends with a basket of ``points``, and goes out in that stoppage."""
    match = Match().lineup(OWN, OWN_FIVE).lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"])
    match.score(OWN, 2, 20, player="a").substitution(OWN, "e", "f", at=30).score(RIVAL, points, 50, player="r1").substitution(OWN, "f", "e", at=50)
    return match.score(OWN, 2, 70, player="a").document()


@pytest.mark.parametrize("order", [(2, 3), (3, 2)])
def test_the_merge_rates_the_defence_of_a_lineup_without_own_possessions_regression(order):
    """Review of #1218: with the possessions of each side apart, a lineup can have rival possessions and none of its own. Merged, its DRtg is over all its rival possessions
    (5 points in 2 possessions: 250), not the one of its first game."""
    repo = BasketballRepository(MagicMock())
    key = ("a", "b", "c", "d", "f")
    rows = [_lineups(_only_defends(points), OWN, 5)[key] for points in order]
    assert [(r["possessions"], r["opp_possessions"]) for r in rows] == [(0, 1), (0, 1)]
    total = dict(rows[0])
    repo._merge_lineup_stats(total, rows[1])
    assert total["drtg"] == 250.0 and total["net_rating"] == round(total["ortg"] - 250.0, 1)


def test_the_free_throw_rate_of_a_lineup_is_a_percentage_like_the_other_factors_regression():
    """#1166: FTr was a ratio (0.27) in the lineups and the IN/OUT and a percentage (27.0) in the rest of the tables; it is FTA / FGA in %, as eFG%, TOV% and ORB%, one decimal, in the real game."""
    from src.pbp.onoff_stats import lineup_row

    checked = 0
    for team in game_onoff(GAME, False).fives.values():
        for bucket in team.values():
            fga = bucket["fga_2"] + bucket["fga_3"]
            if fga:
                assert lineup_row(bucket)["ftr"] == round(bucket["fta"] / fga * 100, 1)
                checked += 1
    assert checked > 10


def test_the_merge_of_games_rates_the_free_throws_over_the_field_goals_of_all_of_them_in_percent_regression():
    """#1166: the FTr of two lineups of the real game, merged as the games of a lineup are, is FTA / FGA of the sum in % (one decimal), not the mean of their rates and not a 0-1 ratio."""
    repo = BasketballRepository(MagicMock())
    team = next(iter(game_onoff(GAME, False).fives))
    rows = [stats for stats in _lineups(GAME, team, 5).values() if stats["fta"] and stats["fga"]]
    assert len(rows) >= 2
    first, second = dict(rows[0]), dict(rows[1])

    total = dict(first)
    repo._merge_lineup_stats(total, dict(second))

    assert total["ftr"] == round((first["fta"] + second["fta"]) / (first["fga"] + second["fga"]) * 100, 1)
    assert total["ftr"] > 1                                                        # a percentage: a ratio would be below 1
