"""What a factor has COST, and what can still be won with it (issue #1447).

The alert said «nos cuesta unos 17 puntos cada 100 posesiones»: a figure adjusted towards the season, neither what had happened nor what could be expected, and in a factor in which the two teams were
level it could say 16. In 9,818 team-games of the archive only 5 to 8 % of the deviation of the first half goes on in the second (none in the free throws), and the model took half of it as lasting.
Now the alert tells the points it has cost, which with nothing but shots are the ones of the scoreboard, and the probability counts only the part that lasts.
"""
import re

import pytest

from src.live_core.config import RuleConfig
from src.live_core.modes import MODES, mode_overrides
from src.live_core.win_prob import phi
from tests.builders import OWN, RIVAL, Match

FOULERS = {OWN: ["p1", "p2", "p3", "p4", "p5"], RIVAL: ["r1", "r2", "r3", "r4", "r5"]}


def play(own, rival, every=20):
    """The possessions of the two teams in turn: ``o`` a basket of two, ``3`` a triple, ``x`` a miss (the rival rebounds it), ``t`` a turnover, ``f`` two free throws that go in."""
    match, fouls = Match(), 0
    for i, pair in enumerate(zip(own, rival, strict=True)):
        for j, (team, other, what) in enumerate(((OWN, RIVAL, pair[0]), (RIVAL, OWN, pair[1]))):
            at = every * (2 * i + j)
            if what in "o3":
                match.score(team, 3 if what == "3" else 2, at=at)
            elif what == "x":
                match.miss(team, at=at).rebound(other, at=at + 1)
            elif what == "t":
                match.turnover(team, at=at)
            else:
                match.foul(other, FOULERS[other][fouls % 5], at=at, free_throws=2).score(team, 1, at=at).score(team, 1, at=at)
                fouls += 1
    return match


def lever_alert(match, mode=None, **baselines):
    return next((a for a in match.evaluate(team_baselines=baselines, config=RuleConfig(**mode_overrides(mode))) if a.id == "four_factors_lever"), None)


def levers(match, mode=None, **baselines):
    analysis = match.engine(team_baselines=baselines, config=RuleConfig(**mode_overrides(mode))).analyze(match.snapshot())
    return {row["id"]: row for row in analysis["win_levers"]}, analysis


# -- the alert ------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("own, rival, points", [("oxx" * 10, "ox" * 15, 10), ("oxxx" * 7, "ox" * 14, 14)])
def test_with_nothing_but_shots_what_the_shooting_has_cost_is_the_scoreboard_regression(own, rival, points):
    match = play(own, rival)
    score, alert = match.snapshot()["score"], lever_alert(match)
    assert score[RIVAL] - score[OWN] == points
    assert f"nos ha costado unos {points} puntos." in alert.message and alert.evidence["cost_pts"] == points
    assert "cada 100" not in alert.message


@pytest.mark.parametrize("own", ["ox" * 10, "ox" * 8 + "3xxx"], ids=["iguales", "un punto"])
def test_a_factor_that_has_cost_nothing_is_not_said_however_much_we_usually_lose_in_it_regression(own):
    """The season says that this rival shoots better, and today it does not: the alert said «acertamos el 50 % frente al 50 % del rival: nos cuesta unos 20 puntos cada 100 posesiones»."""
    assert lever_alert(play(own, "ox" * 10), four_factors_prior={"efg": -0.15}) is None


def test_then_the_factor_that_does_cost_points_is_the_one_said_regression():
    """The same season, and four balls lost in twenty possessions: it is the turnovers, not the shooting."""
    alert = lever_alert(play("oxoxt" * 4, "ox" * 10), four_factors_prior={"efg": -0.15})
    assert alert.evidence["lever"] == "tov" and re.search(r"Balón: .*: nos ha costado unos 3 puntos\.", alert.message)


@pytest.mark.parametrize("own, cost, said_in", [
    ("ox" * 9 + "xx", 2.0, {"aggressive", "medium"}),
    ("ox" * 8 + "xxxx", 4.0, {"aggressive", "medium", "conservative"}),
    ("ox" * 9 + "3x", 0.0, set()),
], ids=["dos puntos", "cuatro", "ninguno"])
def test_the_alert_mode_decides_how_many_points_are_enough(own, cost, said_in):
    """The staff chooses how many alerts it wants (#130): the least cost of a lever goes with the mode, in the alert and in the list."""
    match, usual = play(own, "ox" * 10), {"four_factors_prior": {"efg": -0.15}}
    assert {mode for mode in MODES if lever_alert(match, mode, **usual)} == said_in
    assert {mode for mode in MODES if "efg" in levers(match, mode)[0]} == said_in
    assert all(levers(match, mode)[0]["efg"]["cost_pts"] == cost for mode in said_in)


# -- the levers of the probability ------------------------------------------------------------------------------------------------------


def test_the_shooting_has_cost_ten_points_and_what_is_left_can_give_back_the_part_that_lasts_regression():
    rows, analysis = levers(play("oxx" * 10, "ox" * 15))
    now, lever = analysis["win_prob"], rows["efg"]
    assert lever["cost_pts"] == 10.0
    assert lever["gain_pts"] == pytest.approx(10 * now["poss_remaining"] / (30 + 740), abs=0.01)
    assert lever["gain"] == pytest.approx(phi((now["projected_margin"] + lever["gain_pts"]) / now["sd"]) - now["p"], abs=1e-3) and lever["gain"] > 0


def test_the_cost_is_measured_against_what_is_usual_in_this_matchup():
    rows, _ = levers(play("oxx" * 10, "ox" * 15), four_factors_prior={"efg": -0.10})
    assert rows["efg"]["cost_pts"] == pytest.approx(4.0)              # ten points of difference, six of them usual
    rows, _ = levers(play("oxx" * 10, "ox" * 15), four_factors_prior={"efg": -0.15})
    assert "efg" not in rows                                           # one point is not a lever


def test_a_factor_that_goes_better_than_usual_is_not_a_lever():
    rows, _ = levers(play("ox" * 15, "oxx" * 10))
    assert "efg" not in rows


def test_there_are_no_levers_until_there_is_enough_game():
    assert levers(play("oxx" * 4, "ox" * 6))[1]["win_levers"] == []


def test_the_free_throws_say_where_the_points_were_lost_but_there_is_nothing_to_win_back_regression():
    """Whoever goes to the line less in the first half does not do it in the second: the deviation corrects itself (-5.7 %)."""
    rows, _ = levers(play("ox" * 10, "oxoxf" * 4))
    assert rows["ftr"]["cost_pts"] > 5 and (rows["ftr"]["gain"], rows["ftr"]["gain_pts"]) == (0.0, 0.0)


def test_the_levers_come_by_what_they_have_cost():
    """Four balls lost cost less than ten points of shooting."""
    _, analysis = levers(play("oxxot" * 5, "oooox" * 5))
    assert [(row["id"], row["cost_pts"]) for row in analysis["win_levers"] if row["id"] != "pace"] == [("efg", 12.0), ("tov", 4.0)]
