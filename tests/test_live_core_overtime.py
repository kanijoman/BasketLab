"""What is left to play once the 40 minutes are over (issue #1444).

The projection counted the possessions left of the regulation, which in an overtime are none: a drawn one was always 50 %, whoever was the favourite and the local team, and the levers disappeared.
In the 199 overtimes of the archive the local team won 37 % of the ones it was expected to lose by more than 5 points and 59 % of the ones it was expected to win by 5 to 10.
"""
import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.clock import game_length, period_start
from src.live_core.engine import LiveEngine
from tests.builders import OWN, RIVAL, Match

BETTER_SHOOTERS = {"four_factors_prior": {"efg": 0.10, "tov": 0.0, "orb": 0.0, "ftr": 0.0}}      # we usually shoot better than them, and today we do not


def drawn_until(end):
    """A basket of each team every 40 seconds, up to the second ``end``."""
    match = Match()
    for at in range(0, end, 40):
        match.score(OWN, 2, at=at).score(RIVAL, 2, at=at + 20)
    return match


def analysis(match, home=OWN, clock=None, **baselines):
    """What the app shows of a match, read from its FEB document."""
    snapshot = LiveEngine().update(match.document(home=home, clock=clock))
    return AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, team_baselines=baselines).analyze(snapshot)


def overtime(left, period=5, **kw):
    """The analysis of a drawn game with ``left`` seconds on the clock of an overtime."""
    return analysis(drawn_until(game_length(period) - 300), clock=(period, left), **kw)


def at_the_pace_seen(out, seconds):
    return pytest.approx(out["pace"]["current40"] * seconds / 2400, abs=0.06)


@pytest.mark.parametrize("net, home, favourite", [(0.0, OWN, True), (0.0, RIVAL, False), (10.0, RIVAL, True), (-10.0, OWN, False)])
def test_a_drawn_overtime_is_better_for_who_was_expected_to_win_regression(net, home, favourite):
    p = overtime(240, home=home, net_rtg_prior=net)["win_prob"]["p"]
    assert p != 0.5 and (p > 0.5) == favourite


@pytest.mark.parametrize("period, left", [(5, 300), (5, 120), (5, 30), (6, 120)])
def test_the_possessions_left_are_the_ones_of_the_overtime_regression(period, left):
    out = overtime(left, period)
    assert out["win_prob"]["poss_remaining"] == out["four_factors"]["projection"]["poss_remaining"] == at_the_pace_seen(out, left)
    assert out["pace"]["projected_possessions"] - out["pace"]["possessions"] == at_the_pace_seen(out, left)


@pytest.mark.parametrize("period", [4, 5])
def test_a_draw_at_the_buzzer_has_a_whole_overtime_to_play_regression(period):
    """Between the 4th quarter and the overtime the staff has two minutes to look at the card: the game is not over."""
    at_the_buzzer = analysis(drawn_until(game_length(period)).period_end(period), net_rtg_prior=6.0)
    overtime_starts = overtime(300, period + 1, net_rtg_prior=6.0)
    assert at_the_buzzer["win_prob"] == overtime_starts["win_prob"] and at_the_buzzer["win_prob"]["p"] > 0.5


@pytest.mark.parametrize("period", [4, 5])
@pytest.mark.parametrize("winner, p", [(OWN, 1.0), (RIVAL, 0.0)])
def test_a_game_that_somebody_won_has_nothing_left_to_play(period, winner, p):
    match = drawn_until(game_length(period)).buzzer(winner, 2, period)
    out = analysis(match, net_rtg_prior=-20.0 if winner == OWN else 20.0)
    assert (out["win_prob"]["p"], out["win_prob"]["poss_remaining"]) == (p, 0.0)
    assert out["pace"]["projected_possessions"] == out["pace"]["possessions"]


def test_the_levers_come_back_in_the_overtime_and_are_worth_less_as_it_ends_regression():
    gains = [{row["id"]: row["gain_pts"] for row in overtime(left, **BETTER_SHOOTERS)["win_levers"]}.get("efg", 0.0) for left in (300, 180, 60)]
    assert gains == sorted(gains, reverse=True) and gains[0] > gains[1] > 0


def test_the_quarters_still_count_what_is_left_of_the_40_minutes():
    out = analysis(drawn_until(period_start(4)), clock=(4, 300))
    expected = out["four_factors"]["projection"]["pace40"]      # the usual pace still weighs a little
    assert out["win_prob"]["poss_remaining"] == pytest.approx(expected * 300 / 2400, abs=0.06)
