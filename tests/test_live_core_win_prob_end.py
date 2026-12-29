"""The last two minutes of the win probability: who has the ball, the free throws that wait and the overtime a tie brings (issue #1446).

The model only saw the score and the clock: one point down with the ball and with the rival in possession were the same 21 %, and in the archive (4,148 games) the first ones win 37 % and the others 13 %.
Every situation is played with ``Match``; the figures of the archive are in docs/evaluaciones/2026-12-29_probabilidad-y-palancas.md.
"""
import pytest

from builders import OWN, RIVAL, Match
from src.live_core.advice import AdviceEngine
from src.live_core.clock import game_length

END = 2400


def level_until(end):
    """A basket of each team every 40 seconds: the game is level at ``end``."""
    match = Match()
    for at in range(0, end - 39, 40):
        match.score(OWN, 2, at=at).score(RIVAL, 2, at=at + 20)
    return match


def finish(margin, left, ball=None, period=4):
    """``left`` seconds to play with our team ``margin`` points ahead (behind if negative) and the ``ball`` in the hands of a team (None: a shot is in the air)."""
    end = game_length(period)
    before = end - max(left, 100) - 20
    match = level_until(before)
    for _ in range(abs(margin)):
        match.score(OWN if margin > 0 else RIVAL, 1, at=before)
    match.miss(RIVAL if ball == OWN else OWN, at=end - left)
    return match.rebound(ball, at=end - left) if ball else match


def chance(match, team=OWN, **baselines):
    """The probability of ``team`` as the app shows it, with nobody at home."""
    snapshot = {**match.snapshot(), "home_id": None}
    return AdviceEngine(own_team_id=team, rival_team_id=RIVAL if team == OWN else OWN, team_baselines=baselines).analyze(snapshot)["win_prob"]["p"]


@pytest.mark.parametrize("period", [4, 5])
@pytest.mark.parametrize("left", [90, 30, 10])
def test_a_level_game_is_better_for_who_has_the_ball_regression(left, period):
    with_it, without, loose = (chance(finish(0, left, ball, period)) for ball in (OWN, RIVAL, None))
    assert with_it > 0.53 and without < 0.47 and loose == pytest.approx(0.5, abs=0.02)


def test_one_point_down_with_the_ball_is_worth_more_than_twice_as_much_as_without_it_regression():
    """The archive, between 11 and 20 seconds: 37 % with the ball and 13 % without it."""
    with_it, without = chance(finish(-1, 15, OWN)), chance(finish(-1, 15, RIVAL))
    assert 0.30 < with_it < 0.45 and 0.08 < without < 0.20


def test_before_the_last_two_minutes_the_ball_does_not_count():
    """The figure would jump at every possession, and the ball is hardly worth anything with so much to play. (What is left of difference is the shot that somebody missed.)"""
    assert chance(finish(-1, 121, OWN)) == pytest.approx(chance(finish(-1, 121, RIVAL)), abs=0.005)
    assert chance(finish(-1, 120, OWN)) > chance(finish(-1, 120, RIVAL)) + 0.05


def test_the_ball_is_worth_less_when_there_is_no_time_to_use_it():
    values = [chance(finish(-2, left, OWN)) for left in (8, 4, 1)]
    assert values == sorted(values, reverse=True) and values[-1] < 0.05


@pytest.mark.parametrize("match", [finish(-1, 20, OWN), finish(2, 6, RIVAL), finish(0, 1), finish(0, 40, RIVAL, period=5),
                                   finish(-1, 5, RIVAL).foul(RIVAL, "r1", at=END - 5, free_throws=2)], ids=["-1", "+2", "0", "prórroga", "tiros"])
def test_what_one_team_wins_the_other_loses(match):
    assert chance(match, OWN, net_rtg_prior=4.0) + chance(match, RIVAL, net_rtg_prior=-4.0) == pytest.approx(1.0, abs=2e-4)


# -- free throws that wait ------------------------------------------------------------------------------------------------------------


def on_the_line(margin, left, shots=2, kind="personal"):
    return finish(margin, left, OWN).foul(RIVAL, "r1", at=END - left, kind=kind, free_throws=shots)


def at_the_buzzer(margin, shots):
    """The rival makes a foul of ``shots`` free throws with the clock at zero (none: the game is over)."""
    match = finish(margin, 1, OWN)
    return match.foul(RIVAL, "r1", at=END, clock=(4, 0), free_throws=shots) if shots else match.period_end(4)


def test_one_point_down_with_two_free_throws_is_an_even_game_regression():
    """The archive, in the last 30 seconds: whoever goes to the line one down with two wins 54 %, and the model said 18 %."""
    p = [chance(on_the_line(-1, 10))]
    p.append(chance(on_the_line(-1, 10).miss(OWN, at=END - 10, kind="ft")))
    p.append(chance(on_the_line(-1, 10).score(OWN, 1, at=END - 10)))
    assert 0.42 < p[0] < 0.62 and p[1] < p[0] < p[2]


def test_the_last_free_throw_hands_the_ball_over():
    """Level after the second one, and the rival attacks."""
    assert chance(on_the_line(-2, 10).score(OWN, 1, at=END - 10).score(OWN, 1, at=END - 10)) < 0.45


def test_a_foul_that_also_gives_the_ball_is_worth_more_than_a_personal_one():
    assert chance(on_the_line(-2, 15, kind="flagrant")) > chance(on_the_line(-2, 15)) + 0.10


@pytest.mark.parametrize("margin, shots, expected", [(-1, 2, 0.72), (0, 2, 0.961), (-2, 2, 0.259), (0, 1, 0.86)])
def test_with_the_clock_at_zero_the_free_throws_decide_regression(margin, shots, expected):
    """A foul at the buzzer: the game was over for the model (0 % one down) and there were two free throws to come. One down, both go in (0.72 x 0.72) or one does (0.40) and there is an overtime."""
    assert chance(at_the_buzzer(margin, shots)) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("margin, shots, expected", [(-3, 2, 0.0), (1, 1, 1.0), (3, 2, 1.0), (-1, 0, 0.0)])
def test_with_the_clock_at_zero_what_the_free_throws_cannot_change_is_certain_regression(margin, shots, expected):
    """Three down with two free throws had 2 % (a curve gives something to results that do not exist)."""
    assert chance(at_the_buzzer(margin, shots)) == expected


def test_with_the_clock_at_zero_the_free_throws_of_both_teams_count_regression():
    """Level, two of ours and one of theirs for a technical: more of ours go in 63.1 % of the times and as many 31.2 %, which is an overtime."""
    match = at_the_buzzer(0, 2).foul(OWN, "p2", at=END, clock=(4, 0), kind="technical", free_throws=1)
    assert chance(match) == pytest.approx(0.631 + 0.312 / 2, abs=0.004)


@pytest.mark.parametrize("period", [1, 2, 3])
def test_the_free_throws_at_the_buzzer_of_another_quarter_do_not_decide_the_game(period):
    end = game_length(4) // 4 * period
    match = level_until(end - 40).score(RIVAL, 1, at=end - 40).foul(RIVAL, "r1", at=end, clock=(period, 0), free_throws=2)
    assert 0.4 < chance(match) < 0.6


def test_when_the_free_throws_at_zero_are_over_the_game_is_too():
    match = finish(-1, 1, OWN).foul(RIVAL, "r1", at=END, clock=(4, 0), free_throws=2)
    assert chance(match.buzzer(OWN, 1, 4).buzzer(OWN, 1, 4)) == 1.0


# -- the overtime ---------------------------------------------------------------------------------------------------------------------


def test_a_level_game_about_to_end_is_already_the_overtime_regression():
    """At 0:01 the model said 50 % and at 0:00, with an overtime to play, 55 %: it forgot the overtime until it came."""
    about_to_end, overtime = chance(finish(0, 1), net_rtg_prior=12.0), chance(level_until(END).period_end(4), net_rtg_prior=12.0)
    assert overtime > 0.53 and about_to_end == pytest.approx(overtime, abs=0.02)


# -- without a package ------------------------------------------------------------------------------------------------------------------


def test_the_first_basket_does_not_decide_a_game_without_a_package_regression():
    """Without the usual pace the model took the one it saw: a possession in 3 seconds was 800 per game, and one alert in five of a fall came in the first five minutes («de 50 % a 9 % en 0:03»)."""
    engine, match = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL), Match()
    said = []
    for at, team in ((3, RIVAL), (15, RIVAL), (40, RIVAL)):
        said += engine.evaluate(match.score(team, 3, at=at).snapshot())
        assert 0.2 < engine.analyze(match.snapshot())["win_prob"]["p"] < 0.5
    assert "win_flip" not in [a.id for a in said]


def test_the_pace_of_a_game_without_a_package_goes_from_the_average_to_the_one_seen():
    def pace(match):
        return match.engine().analyze(match.snapshot())["four_factors"]["projection"]["pace40"]

    fast = level_until(1200)
    seen = fast.engine().analyze(fast.snapshot())["pace"]["current40"]
    assert pace(Match().score(OWN, 2, at=1)) == pytest.approx(70, abs=1.0)
    assert pace(fast) == pytest.approx((seen + 70) / 2, abs=0.6)
