"""The notes of each quarter stick to that quarter's data (issue #419).

Found reviewing Leon-Unibasket: the end of Q3 and of Q4 said "Remontada: de -9 a +12 / de -9 a +9", but the -9 was a point of the 2nd
quarter. A key of a period measures the period (from where it started to where it went), and the pace of the quarter is data in the
summary (against the quarters before and the usual one of both teams) instead of a recommendation to "keep the pace" nobody measured.
"""
import pytest

from src.live_core.advice import AdviceEngine
from tests.builders import OWN, RIVAL, Match
from tests.test_live_core_closing import by_id, end_of, flat, pts

STARTS = {1: 0, 2: 600, 3: 1200, 4: 1800}


def run(team, start, n, step=20, value=2):
    return flat(*[pts(team, start + step * i, value) for i in range(n)])


def scored(team, start, n, value=2):
    """Points with no shot attempt attached: the result of a quarter without touching its possessions."""
    return [[start + 20 * i, team, "pts", value, "p1"] for i in range(n)]


def attempts(team, period, fga, tov=0, orb=0, fta=0):
    """Events of ``team`` inside ``period`` that give ``fga - orb + tov + 0.44 fta`` possessions."""
    t0 = STARTS[period] + 10
    events = [[t0 + i, team, "fg2", 0, "p1"] for i in range(fga)]
    events += [[t0 + 50 + i, team, "tov", 1, "p1"] for i in range(tov)]
    events += [[t0 + 100 + i, team, "orb", 1, "p1"] for i in range(orb)]
    events += [[t0 + 150 + i, team, "ft", 0, "p1"] for i in range(fta)]
    return events


def summary(period, log, **kw):
    engine = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, **kw)
    [alert] = by_id(engine.evaluate(end_of(period, [log])), "period_summary")
    return alert


# --- the keys measure the period ----------------------------------------------------------------------------------------------

def test_a_deficit_of_an_earlier_quarter_is_not_a_comeback_of_this_one_regression():
    """Down 9 in Q2, level at the end of the half and +12 at the end of Q3: Q3 started -0, so its story is the +12 of the quarter."""
    first_half = flat(run(RIVAL, 100, 5, 100), run(OWN, 700, 5, 100))            # Q1 -10, Q2 back to level
    q3 = run(OWN, 1210, 6, 40)                                                    # +12 in Q3 from level
    alert = summary(3, flat(first_half, q3))
    assert "comeback" not in alert.evidence["keys"] and "Remontada" not in alert.message
    assert "Parcial del cuarto: +12" in alert.message


def test_the_first_half_is_summarised_with_its_own_trough():
    log = flat(run(RIVAL, 100, 5, 40), run(OWN, 300, 8, 60))                      # -10, then +6 inside the half
    alert = summary(2, log)
    assert "Remontada en la 1.ª parte: de -10 a +6" in alert.message


def test_a_quarter_that_starts_behind_and_ends_ahead_is_measured_from_where_it_started():
    log = flat(run(RIVAL, 100, 5, 100), run(OWN, 1210, 11, 40))                  # -10 at the start of Q3, +12 at the end
    assert "Remontada en el cuarto: de -10 a +12" in summary(3, log).message


# --- the pace of the quarter is data -----------------------------------------------------------------------------------------

def both(period, fga, **kw):
    return flat(attempts(OWN, period, fga, **kw), attempts(RIVAL, period, fga, **kw))


def test_the_summary_says_the_pace_of_the_quarter_against_the_quarters_before():
    log = flat(both(1, 15), both(2, 15), both(3, 20))                            # 60 per 40 min in the first half, 80 in Q3
    alert = summary(3, flat(log, scored(OWN, 1250, 2)))
    assert "Ritmo: 80 posesiones por 40 min frente a 60 antes" in alert.message
    assert alert.evidence["pace"] == {"per40": 80.0, "before40": 60.0, "own_habit40": None, "rival_habit40": None}


def test_and_against_the_usual_pace_of_both_teams_when_the_package_has_it():
    alert = summary(1, both(1, 17), team_baselines={"pace_own_per_40": 70.0, "pace_rival_per_40": 64.0})     # 68 per 40 min
    assert "Ritmo: 68 posesiones por 40 min (habitual: 70 el nuestro y 64 el rival)" in alert.message
    assert alert.evidence["pace"]["own_habit40"] == 70.0 and alert.evidence["pace"]["before40"] is None


def quarter(match, period, shots, winner=None):
    """``shots`` possessions of each team, all missed and rebounded by the other but for three baskets of the ``winner``."""
    for i in range(2 * shots):
        team, other, at = (OWN, RIVAL, STARTS[period] + 10 + 14 * i) if i % 2 == 0 else (RIVAL, OWN, STARTS[period] + 10 + 14 * i)
        if team == winner and i < 6:
            match.score(team, 2, at=at)
        else:
            match.miss(team, at=at).rebound(other, at=at + 2)
    return match.period_end(period)


@pytest.mark.parametrize("winner", [OWN, RIVAL, None])
@pytest.mark.parametrize("before, now, said", [(15, 20, "Ritmo: 80 posesiones por 40 min frente a 60 antes"), (20, 14, "Ritmo: 56 posesiones por 40 min frente a 80 antes")])
def test_the_pace_of_the_quarter_is_data_and_never_a_key_nor_an_advice_regression(before, now, said, winner):
    """#1448: «Mantener el ritmo alto que nos ha favorecido» asked to go on with something that does not predict the next minutes. The line of the summary stays."""
    [alert] = by_id(quarter(quarter(quarter(Match(), 1, before), 2, before), 3, now, winner).evaluate(), "period_summary")
    assert said in alert.message and "pace" not in alert.evidence["keys"]
    assert not any("ritmo" in p["message"].lower() for p in alert.proposal)


def test_the_comeback_no_longer_claims_anything_about_the_pace():
    alert = summary(3, flat(run(RIVAL, 100, 5, 100), run(OWN, 1210, 11, 40)))
    assert "Remontada" in alert.message and "ritmo" not in alert.message.lower()


def test_without_enough_play_in_the_window_there_is_no_pace_line_and_no_claim_about_it():
    alert = summary(1, run(OWN, 100, 6))
    assert "Ritmo" not in alert.message and "ritmo" not in alert.message.lower()
