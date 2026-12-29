"""Rules that read the last actions do not speak while the play-by-play is behind the scoreboard (feedback 0.4.0, #564; #1443).

FEB's header (the score the staff sees) arrives before the play-by-play lines: «Triples fríos 0/7» was said when the triple that broke the streak was already on the scoreboard but not yet in the log.
This is the pattern of ``lineup_settle`` for the score: a rule of recent actions waits until the log has caught up with the header, and stops waiting if the difference does not go away (a correction of
the table can leave the log with other points for the rest of the game).

Until #1443 the guard compared the score the engine counts from the log with that same log, so it never acted, and these tests did not see it because they wrote the snapshot by hand: now everything
enters through FEB's document (``Match.document``), as in the app.
"""
from pathlib import Path

import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.config import RuleConfig
from src.live_core.engine import LiveEngine
from src.live_core.recorded_feed import RecordedFeed
from tests.builders import OWN, RIVAL, Match, by_id, ids

WAIT = RuleConfig().log_lag_max_s
COLD = "cold_3p_streak"


class Followed:
    """A match followed poll by poll like the app does: every document goes through ONE engine and ONE set of rules, which remember."""

    def __init__(self):
        self.engine, self.rules = LiveEngine(), AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL)

    def poll(self, match, **header):
        return self.rules.evaluate(self.engine.update(match.document(**header)))


def cold_threes(missed=7):
    """Seven triples of ours missed in a row, the last one at 160 s."""
    match = Match()
    for i in range(missed):
        match.miss(OWN, at=100 + 10 * i, kind="fg3", player="p1").rebound(RIVAL, at=101 + 10 * i)
    return match


def at(second):
    """The clock of the header (first quarter)."""
    return 1, 600 - second


# --- the scoreboard of the document -------------------------------------------------------------------------------------------------------

def test_the_snapshot_says_the_points_of_the_scoreboard_apart_from_those_of_the_log_regression():
    match = Match().score(OWN, 2, at=60).score(RIVAL, 3, at=90)
    snap = LiveEngine().update(match.document(ahead={OWN: 3}))
    assert snap["scoreboard"] == {OWN: 5, RIVAL: 3} and snap["score"] == {OWN: 2, RIVAL: 3}


@pytest.mark.parametrize("points", [None, "", "-"])
def test_a_header_that_does_not_say_the_points_is_no_scoreboard_and_nothing_waits(points):
    document = cold_threes().document()
    document["HEADER"]["TEAM"][0]["pts"] = points
    snap = LiveEngine().update(document)
    assert snap["scoreboard"] is None
    assert COLD in ids(AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL).evaluate(snap))


# --- waiting ------------------------------------------------------------------------------------------------------------------------------

def test_a_cold_streak_waits_while_the_scoreboard_is_ahead_of_the_log_regression():
    assert COLD not in ids(Followed().poll(cold_threes(), ahead={OWN: 3}))              # a made three is on the scoreboard, not in the log yet
    assert COLD in ids(Followed().poll(cold_threes()))                                  # the same log with a scoreboard that agrees speaks


def test_the_make_that_was_missing_ends_the_streak_and_it_is_never_said():
    game, match = Followed(), cold_threes()
    game.poll(match, ahead={OWN: 3})
    assert COLD not in ids(game.poll(match.score(OWN, 3, at=172)))


def test_it_speaks_once_the_log_has_caught_up_if_the_streak_still_holds():
    game, match = Followed(), cold_threes()
    game.poll(match, ahead={RIVAL: 2})                                                  # a basket of the rival: our triples are as cold as before
    assert COLD in ids(game.poll(match.score(RIVAL, 2, at=172)))


def test_a_difference_that_never_goes_away_is_not_waited_for_forever():
    game, match = Followed(), cold_threes()
    said = {t: COLD in ids(game.poll(match, ahead={OWN: 2}, clock=at(t))) for t in range(200, 200 + WAIT + 10, 10)}
    assert [t for t, spoken in said.items() if spoken] == [200 + WAIT]


def test_a_new_lag_on_top_of_an_old_difference_waits_again():
    game, match = Followed(), Match().miss(OWN, at=20).rebound(RIVAL, at=21)
    for t in range(30, 170, 10):
        game.poll(match, ahead={OWN: 2}, clock=at(t))                                   # a correction of the table: normal by now
    for i in range(7):
        match.miss(OWN, at=170 + 5 * i, kind="fg3", player="p1").rebound(RIVAL, at=171 + 5 * i)
    assert COLD not in ids(game.poll(match, ahead={OWN: 5}, clock=at(210)))
    assert COLD in ids(game.poll(match, ahead={OWN: 2}, clock=at(220)))


def test_an_old_difference_that_goes_away_does_not_hide_the_next_lag():
    """The line the table forgot is written minutes later: from then on a scoreboard two points ahead is a lag again."""
    game, match = Followed(), Match().miss(OWN, at=20).rebound(RIVAL, at=21)
    for t in range(30, 170, 10):
        game.poll(match, ahead={OWN: 2}, clock=at(t))
    game.poll(match.late("score", OWN, 2, at=25), clock=at(170))
    for i in range(7):
        match.miss(OWN, at=170 + 5 * i, kind="fg3", player="p1").rebound(RIVAL, at=171 + 5 * i)
    assert COLD not in ids(game.poll(match, ahead={OWN: 2}, clock=at(210)))


def test_a_scoreboard_behind_the_log_is_not_a_lag():
    match = cold_threes().score(RIVAL, 2, at=190)
    assert COLD in ids(Followed().poll(match, ahead={RIVAL: -2}))


def test_a_rule_that_does_not_read_the_last_actions_never_waits():
    match = cold_threes()
    for i in range(4):
        match.foul(OWN, "p1", at=170 + i, drawn_by="r1")
    assert "foul_trouble" in ids(Followed().poll(match, ahead={OWN: 5}))


def test_a_real_lag_nobody_says_there_is_no_basket_when_the_triple_is_on_the_scoreboard_regression():
    """A real recording, 4th quarter with 7:24 left: the scoreboard already has the triple of the team that had gone 3:13 without a field goal, the play-by-play does not."""
    own, rival, second = "1008631", "1008895", 3907.5
    snap = LiveEngine().update(RecordedFeed.load(Path(__file__).parent / "recordings" / "2524475.rec.json.gz").document_at(second))
    assert snap["scoreboard"][own] == snap["score"][own] + 3 and snap["scoreboard"][rival] == snap["score"][rival]
    said, unguarded = (ids(AdviceEngine(own_team_id=own, rival_team_id=rival).evaluate(s)) for s in (snap, {**snap, "scoreboard": None}))
    assert "fg_drought" in unguarded and "fg_drought" not in said


# --- the summary of the quarter -------------------------------------------------------------------------------------------------------------

def a_quarter():
    """Our side 6-5 in the first quarter by the lines written so far."""
    return Match().score(OWN, 3, at=100).score(RIVAL, 3, at=200).score(RIVAL, 2, at=400).score(OWN, 3, at=500)


def test_the_summary_waits_for_the_basket_that_only_the_scoreboard_has_regression():
    """Zamora-León, end of the 3rd quarter: the scoreboard said 48-30 with 0:00 and the log 45-30, one second later 48-30. A summary said then would add up wrong."""
    game, match = Followed(), a_quarter()
    assert "period_summary" not in ids(game.poll(match, ahead={OWN: 2}, clock=(1, 0)))
    [said] = by_id(game.poll(match.score(OWN, 2, at=596), clock=(1, 0)), "period_summary")
    assert said.message.startswith("Fin del 1.er cuarto: marcador 8-5 (+3)")


def test_the_summary_also_waits_for_a_scoreboard_that_is_behind_the_log():
    """The two halves of a poll are not of the same instant: the header may be the older one."""
    game, match = Followed(), a_quarter()
    assert "period_summary" not in ids(game.poll(match, ahead={OWN: -3}, clock=(1, 0)))
    [said] = by_id(game.poll(match, clock=(1, 0)), "period_summary")
    assert "marcador 6-5 (+1)" in said.message


def test_at_the_change_of_period_the_summary_is_said_with_the_score_of_the_scoreboard():
    """The header goes to the 10:00 of the next quarter during the break: whatever is missing then is a correction, and the staff needs the summary."""
    game, match = Followed(), a_quarter()
    assert "period_summary" not in ids(game.poll(match, ahead={OWN: 2}, clock=(1, 0)))
    [said] = by_id(game.poll(match, ahead={OWN: 2}, clock=(2, 600)), "period_summary")
    assert "marcador 8-5 (+3)" in said.message
    assert said.evidence["score"] == {"own": 8, "rival": 5} and said.evidence["log_score"] == {"own": 6, "rival": 5}


def test_a_basket_of_the_next_quarter_is_not_in_the_score_of_the_one_that_ended_regression():
    match = a_quarter().score(RIVAL, 3, at=606)
    [said] = by_id(Followed().poll(match, clock=(2, 592)), "period_summary")
    assert "marcador 6-5 (+1)" in said.message

def test_a_basket_of_the_next_quarter_that_only_the_scoreboard_has_is_not_given_to_the_one_that_ended_regression():
    """Eight seconds into the 2nd quarter the log does not have its first basket yet: «Fin del 1.er cuarto: marcador 6-7», and never taken back."""
    game, match = Followed(), a_quarter()
    assert "period_summary" not in ids(game.poll(match, ahead={RIVAL: 2}, clock=(2, 592)))
    [said] = by_id(game.poll(match.score(RIVAL, 2, at=606), clock=(2, 590)), "period_summary")
    assert "marcador 6-5 (+1)" in said.message


def test_a_difference_that_stays_holds_the_summary_only_while_the_scoreboard_could_tell_it():
    game, match = Followed(), a_quarter()
    said = {second: "period_summary" in ids(game.poll(match, ahead={RIVAL: 2}, clock=(2, 600 - second))) for second in (4, 10, 11)}
    assert said == {4: False, 10: False, 11: True}
