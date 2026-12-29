"""The score in the alerts reads like the scoreboard (feedback 0.4.0, #560): the local team first, and the header's score when the play-by-play disagrees.

Unicaja - León, 1st quarter: the scoreboard said 24-22 and the end-of-quarter notice said 22-26 (a scoring correction of the table left the log with other points
than the header). And the partial must read in the same direction as the game score, not always with our team first.

The scoreboard is the header of FEB's document, so the summary is asked with documents, polled like the app does (#1443: written by hand in the snapshot, nobody saw that the engine did not read it).
"""
import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.engine import LiveEngine
from src.live_core.score_text import score_text
from tests.builders import OWN, RIVAL, Match, by_id


def first_quarter(*baskets):
    match = Match()
    for team, at, points in baskets:
        match.score(team, points, at=at)
    return match


def summary(match, ahead=None, home=None, clock=(1, 0)):
    """What is said at the end of the first quarter. The difference between the scoreboard and the log, if any, has been there since the 5:00: it is a correction, not a delay."""
    engine, rules = LiveEngine(), AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL)
    for moment in ((1, 300), clock):
        alerts = rules.evaluate(engine.update(match.document(ahead=ahead, clock=moment, home=home)))
    [alert] = by_id(alerts, "period_summary")
    return alert


# --- the text -----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("home, expected", [
    (OWN, "24-22 (+2)"),                          # we are the local team: our points first, the difference as before
    (None, "24-22 (+2)"),                         # an old snapshot without the local team keeps our team first
    (RIVAL, "22-24 (+2 para nosotros)"),          # the local team is the rival: its points first, and the sign says whose it is
])
def test_the_score_text_goes_in_the_order_of_the_scoreboard(home, expected):
    assert score_text({"home_id": home} if home else {}, OWN, 24, 22) == expected


def test_a_difference_against_us_is_signed_for_us_in_both_orders():
    assert score_text({"home_id": OWN}, OWN, 20, 26) == "20-26 (-6)"
    assert score_text({"home_id": RIVAL}, OWN, 20, 26) == "26-20 (-6 para nosotros)"


# --- the summary ------------------------------------------------------------------------------------------------------------------------------

def test_the_summary_uses_the_score_of_the_header_when_the_log_disagrees_regression():
    """The log has 6-8 (a basket of the table was corrected afterwards) but FEB's header, what the staff sees on the scoreboard, says 8-5."""
    match = first_quarter((OWN, 100, 3), (RIVAL, 150, 3), (RIVAL, 200, 3), (OWN, 250, 3), (RIVAL, 290, 2))
    alert = summary(match, ahead={OWN: 2, RIVAL: -3})
    assert "marcador 8-5 (+3)" in alert.message and "1.er cuarto 8-5 (+3)" in alert.message
    assert alert.evidence["score"] == {"own": 8, "rival": 5}
    assert alert.evidence["log_score"] == {"own": 6, "rival": 8}            # what the log said, kept for the diagnosis


def test_the_summary_reads_like_the_scoreboard_when_the_rival_is_the_local_team():
    alert = summary(first_quarter((OWN, 100, 3), (RIVAL, 200, 3)), ahead={RIVAL: 2}, home=RIVAL)
    assert "marcador 5-3 (-2 para nosotros)" in alert.message                # 3 is ours: the local (rival) 5 goes first


def test_a_header_that_is_still_zero_or_belongs_to_the_next_period_is_not_used():
    match = first_quarter((OWN, 100, 3), (RIVAL, 200, 2))
    assert "marcador 3-2 (+1)" in summary(match, ahead={OWN: -3, RIVAL: -2}).message                       # a header that never says the points (0-0 all along)
    assert "marcador 3-2 (+1)" in summary(match, ahead={OWN: 6, RIVAL: 5}, clock=(2, 570)).message          # polled 30 s into the next period: its points are in the header


# --- the timeouts --------------------------------------------------------------------------------------------------------------------------

def timeout_alert(home, called_by=OWN):
    from tests.test_live_core_timeout_review import RIVAL_RUN, T, at, by_id as ids, engine
    snapshot = at(T + 10, RIVAL_RUN, own_timeouts=[T] if called_by == OWN else [], rival_timeouts=[T] if called_by == RIVAL else [], score={OWN: 17, RIVAL: 22})
    if home:
        snapshot["home_id"] = home
    [alert] = ids(engine().evaluate(snapshot), "timeout_review")
    return alert


def test_the_timeout_review_writes_the_game_and_the_run_in_the_order_of_the_scoreboard():
    own_home, rival_home = timeout_alert(OWN), timeout_alert(RIVAL)
    assert "(2.º cuarto" in own_home.message and "17-22): para cortar el parcial rival (0-9)" in own_home.message
    assert "22-17): para cortar el parcial rival (9-0)" in rival_home.message           # the local team (the rival) first in both numbers


def test_the_rival_run_also_reads_in_the_order_of_the_scoreboard():
    from tests.test_live_core_timeout_review import RIVAL_RUN, at, by_id as ids, engine
    snapshot = at(780, RIVAL_RUN, players={})
    [own_home] = ids(engine().evaluate(snapshot), "rival_run")
    snapshot["home_id"] = RIVAL
    [rival_home] = ids(engine().evaluate(snapshot), "rival_run")
    assert "Parcial de 0-9 en contra" in own_home.message and "Parcial de 9-0 en contra" in rival_home.message
