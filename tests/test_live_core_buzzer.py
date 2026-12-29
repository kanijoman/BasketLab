"""What is done with the clock at 0:00 belongs to the quarter that ends, and to no other (issue #1442).

The second a quarter ends is the one the next one starts, and the windows of the log include both of their ends: a basket at the buzzer added to the two quarters. In the archive there are 503 of them
(1,069 points) in the first three quarters of 4,909 games. The time cannot tell them from a free throw at the 10:00 of the next quarter, so every entry of the log says its period.
"""
import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.clock import period_start
from src.live_core.engine import LiveEngine
from src.live_core.jerseys import infer_numbers
from src.live_core.postmatch import build_report
from src.live_prep.scouting_collect import scout_team
from tests.builders import OWN, RIVAL, Match, by_id

Q2, Q3 = period_start(2), period_start(3)


def alerts(match, advice_id):
    """The alerts of the engine that reads the FEB document of the match."""
    return by_id(AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL).evaluate(LiveEngine().update(match.document())), advice_id)


def buzzer_and_after(*after, team=RIVAL, points=3):
    """A basket of ``team`` at the buzzer of the 1st quarter and the ones of ``after`` (team, points, seconds into the 2nd)."""
    match = Match().score(OWN, 2, at=100).buzzer(team, points, period=1)
    for who, pts, at in after:
        match.score(who, pts, at=Q2 + at)
    return match


def test_every_entry_of_the_log_says_its_period():
    match = Match().score(OWN, 2, at=30).buzzer(OWN, 3, period=1).score(RIVAL, 1, at=Q2).timeout(OWN, at=Q2 + 40)
    log = LiveEngine().update(match.document())["log"]
    assert [(e[0], e[2], e[5]) for e in log if e[2] in ("pts", "timeout")] == [(30, "pts", 1), (600, "pts", 1), (600, "pts", 2), (640, "timeout", 2)]


# -- the windows that do not cross the change of quarter ---------------------------------------------------------------------------------------------------------------

def test_a_basket_at_the_buzzer_is_not_in_the_run_of_the_next_quarter_regression():
    """0-3 at the buzzer and 0-5 after it was «Parcial de 0-8», a critical alert."""
    assert not alerts(buzzer_and_after((RIVAL, 3, 40), (RIVAL, 2, 80)), "rival_run")
    [run] = alerts(buzzer_and_after((RIVAL, 3, 40), (RIVAL, 3, 80), (RIVAL, 2, 100)), "rival_run")
    assert run.evidence["rival_points"] == 8


def test_a_free_throw_at_the_start_of_the_quarter_is_in_its_run():
    """The other side of the same second: a technical between the two quarters."""
    [run] = alerts(buzzer_and_after((RIVAL, 1, 0), (RIVAL, 1, 0), (RIVAL, 3, 40), (RIVAL, 3, 80)), "rival_run")
    assert run.evidence["rival_points"] == 8


def test_our_own_run_and_the_long_one_do_not_have_it_either_regression():
    assert not alerts(buzzer_and_after((OWN, 3, 40), (OWN, 2, 80), team=OWN), "own_run")
    assert not alerts(buzzer_and_after((RIVAL, 3, 160), (RIVAL, 3, 200), (RIVAL, 2, 240)), "long_run")


@pytest.mark.parametrize("team, advice_id", [(OWN, "own_hot_player"), (RIVAL, "rival_hot_run")])
def test_a_player_is_not_on_a_streak_for_a_basket_of_the_quarter_before_regression(team, advice_id):
    assert not alerts(buzzer_and_after((team, 2, 40), (team, 2, 80), team=team), advice_id)


def test_the_review_of_a_timeout_has_only_what_its_quarter_had_regression():
    match = buzzer_and_after((RIVAL, 2, 30)).timeout(OWN, at=Q2 + 45)
    [review] = alerts(match, "timeout_review")
    assert (review.evidence["own_points"], review.evidence["rival_points"]) == (0, 2)


# -- the summary of a quarter ------------------------------------------------------------------------------------------------------------------------------------------

def played_quarters():
    """10-9 with our three at the buzzer, 4-6 with a three of the rival at the buzzer, and a 3rd quarter that has just started."""
    match = Match()
    for i in range(3):
        match.score(OWN, 2, at=60 + 60 * i).score(RIVAL, 3, at=90 + 60 * i)
    match.score(OWN, 1, at=500).buzzer(OWN, 3, period=1).period_end(1)
    match.score(OWN, 2, at=Q2 + 100).score(OWN, 2, at=Q2 + 200).score(RIVAL, 3, at=Q2 + 300).buzzer(RIVAL, 3, period=2)
    return match


def test_the_halftime_summary_tells_the_two_quarters_apart_regression():
    """The 2nd quarter was 7-6: it had our three of the 1st."""
    [summary] = alerts(played_quarters(), "period_summary")
    assert summary.evidence["period_points"] == {"own": 4, "rival": 6}
    assert "1.ª parte 14-15 (-1); 2.º cuarto 4-6 (-2)" in summary.message


def test_a_free_throw_at_the_start_of_the_next_quarter_is_not_in_the_summary_that_comes_late_regression():
    match = played_quarters().score(RIVAL, 1, at=Q3).score(RIVAL, 2, at=Q3 + 5)
    [summary] = alerts(match, "period_summary")
    assert summary.evidence["period"] == 2 and summary.evidence["period_points"] == {"own": 4, "rival": 6}


def test_the_starts_of_the_quarters_do_not_have_the_buzzer_of_the_one_before_regression():
    """0-3 in the first two minutes of each quarter: with our two baskets at the buzzer there was no deficit to say."""
    match = Match()
    for period in (1, 2, 3):
        match.score(RIVAL, 3, at=period_start(period) + 50).buzzer(OWN, 3, period=period)
    [edges] = [a for a in alerts(match, "period_edge_deficit") if a.evidence["kind"] == "start"]
    assert edges.evidence["nets"] == [-3, -3, -3]


def test_a_run_that_ends_at_the_buzzer_is_told_in_its_quarter_regression():
    """«... al 2.º cuarto 10:00» in the summary of the 1st."""
    match = Match().score(OWN, 2, at=50)
    for at in (300, 360, 420):
        match.score(RIVAL, 3, at=at)
    [summary] = alerts(match.buzzer(RIVAL, 3, period=1).period_end(1), "period_summary")
    assert "(de +2 a -10, en el 1.er cuarto del 9:10 al 0:00)" in summary.message


# -- the post-match report, the scouting of the rival and the numbers of the players -------------------------------------------------------------------------------------

def whole_game():
    """A three at the buzzer of the first three quarters, one at 10:00 of the 2nd (free throw) and a basket in every quarter: 13-6."""
    match = Match()
    for period in (1, 2, 3):
        match.score(RIVAL, 2, at=period_start(period) + 100).buzzer(OWN, 3, period=period)
        if period == 1:
            match.score(OWN, 1, at=Q2)
    return match.score(OWN, 3, at=period_start(4) + 100)


def test_the_quarters_of_the_report_add_up_to_the_final_score_regression():
    report = build_report(whole_game().document(), OWN)
    assert [(p["own"], p["rival"]) for p in report["match"]["periods"]] == [(3, 2), (4, 2), (3, 2), (3, 0)]


def test_a_run_that_starts_at_the_buzzer_has_the_clock_of_its_quarter_regression():
    match = Match().buzzer(OWN, 3, period=1).score(OWN, 3, at=Q2 + 60).score(OWN, 3, at=Q2 + 90).score(RIVAL, 2, at=Q2 + 120).score(RIVAL, 2, at=Q2 + 140)
    [run] = build_report(match.document(), OWN)["runs"]
    assert (run["period"], run["clock"]) == (1, "Q1 00:00")


def test_a_run_and_a_lead_that_start_at_the_ten_minutes_are_of_the_quarter_that_starts_regression():
    """The other side of the same second: a technical between the two quarters was told as «Q1 00:00»."""
    match = Match().score(OWN, 1, at=Q2).score(OWN, 3, at=Q2 + 30).score(OWN, 3, at=Q2 + 60).score(OWN, 2, at=Q2 + 90)
    [run] = build_report(match.document(), OWN)["runs"]
    assert (run["period"], run["clock"]) == (2, "Q2 10:00")
    for start, clock in ((Match().score(OWN, 1, at=Q2), "Q2 10:00"), (Match().buzzer(OWN, 1, period=1), "Q1 00:00")):
        assert build_report(start.document(), OWN)["evolution"]["narrative"][0] == f"Máxima ventaja propia: 1 puntos ({clock})."


def test_the_quarters_of_the_scouting_add_up_too_regression():
    document = whole_game().document()
    document["HEADER"] = {**document["HEADER"], "starttime": "10-10-2026 - 17:00"}
    quarters = scout_team([document], OWN)["quarters"]
    assert [(q["for"], q["against"]) for q in quarters.values()] == [(3, 2), (4, 2), (3, 2), (3, 0)]


def test_a_shot_at_the_buzzer_says_the_number_of_who_made_it_regression():
    log = Match().buzzer(OWN, 3, period=1, player="p7").snapshot()["log"]
    assert infer_numbers(log, [{"quarter": "1", "t": "00:00", "team": "0", "player": "7", "m": "1", "x": "50", "y": "25"}], [OWN, RIVAL]) == {"p7": "7"}
