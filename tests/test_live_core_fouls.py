"""Player foul alerts. A player is eliminated with 5 fouls, so warnings fire early
enough to act: threshold = min(period + 1, 3); 4 fouls is critical; the 5th foul
is a warning that she is out (#1211, feedback 0.8.0: the staff wants to be told)."""

import pytest

from src.live_core.rules_fouls import evaluate_player_fouls, warn_threshold


@pytest.mark.parametrize("period, expected", [(1, 2), (2, 3), (3, 3), (4, 3), (5, 3), (6, 3)])
def test_warn_threshold_by_period(period, expected):
    assert warn_threshold(period) == expected


@pytest.mark.parametrize(
    "pf, period, severity",
    [(1, 1, None), (2, 1, None), (1, 2, None), (2, 2, None), (3, 2, "warning"),
     (2, 3, None), (3, 3, "warning"), (2, 4, None), (3, 4, "warning")],
)
def test_warning_fires_at_threshold(pf, period, severity):
    """Issue #241 (R4): two fouls never alert; three are a warning in any half (#929: the 3rd was information in the first half, below the 2nd)."""
    alert = evaluate_player_fouls("p1", "Ana", pf, period)
    assert (alert.severity if alert else None) == severity
    if alert:
        assert alert.player_id == "p1" and alert.pf == pf


@pytest.mark.parametrize("period", [1, 2, 3, 4])
def test_four_fouls_is_critical_in_any_period(period):
    alert = evaluate_player_fouls("p1", "Ana", 4, period)
    assert alert is not None and alert.severity == "critical"


@pytest.mark.parametrize("period", [1, 2, 3, 4, 5])
def test_the_fifth_foul_is_a_warning_that_she_is_out_regression(period):
    """2536901 (feedback 0.8.0, #1211): S. De la Fuente got her 3rd and 4th foul alerts but nothing at the 5th."""
    alert = evaluate_player_fouls("p1", "Ana", 5, period)
    assert alert is not None and alert.severity == "warning" and alert.pf == 5
    assert "eliminado" in alert.message          # no gender said: the neutral masculine (#475; the agreement is in test_live_core_gender)


def test_the_fifth_foul_is_said_once_and_a_sixth_count_says_nothing():
    assert evaluate_player_fouls("p1", "Ana", 5, 4, last_alerted_pf=5) is None
    assert evaluate_player_fouls("p1", "Ana", 6, 4) is None


@pytest.mark.parametrize("pf", [2, 3])
def test_the_message_counts_the_fouls_of_the_game_not_of_the_period(pf):
    """The count is the personal fouls of the whole game: «3 faltas personales en el periodo 4» was wrong (#1211)."""
    alert = evaluate_player_fouls("p1", "Ana", pf, 1 if pf == 2 else 4, early_notice=True)
    assert f"{pf} faltas personales" in alert.message and "en el periodo" not in alert.message


def test_no_repeat_for_the_same_foul_count():
    first = evaluate_player_fouls("p1", "Ana", 3, 2)
    assert first is not None
    assert evaluate_player_fouls("p1", "Ana", 3, 2, last_alerted_pf=3) is None


def test_new_foul_alerts_again_and_escalates():
    assert evaluate_player_fouls("p1", "Ana", 4, 3, last_alerted_pf=3).severity == "critical"
    assert evaluate_player_fouls("p1", "Ana", 3, 3, last_alerted_pf=2).severity == "warning"


def test_message_is_in_spanish_and_has_evidence():
    alert = evaluate_player_fouls("p1", "Ana", 3, 3)
    assert "Ana" in alert.message and "3" in alert.message
    assert "faltas" in alert.message.lower()


# Issue #622 (feedback 0.4.2, Cultural–Melilla): the staff expected the notice of the 2nd foul before the 3rd in the first half. Decision of the user (28/10/2026):
# own players get a notice at the 2nd foul (a warning since #929) in the 1st and 2nd quarters; the recommender keeps asking without it (a player with two fouls is still a swap).
@pytest.mark.parametrize("period, severity", [(1, "warning"), (2, "warning"), (3, None), (4, None), (5, None)])
def test_the_second_foul_is_a_warning_of_the_first_half_when_asked(period, severity):
    alert = evaluate_player_fouls("p1", "Ana", 2, period, early_notice=True)
    assert (alert.severity if alert else None) == severity
    if alert:
        assert alert.pf == 2 and "2 faltas" in alert.message


@pytest.mark.parametrize("period", [1, 2, 3, 4])
def test_without_asking_two_fouls_still_say_nothing_so_the_recommender_is_unchanged(period):
    assert evaluate_player_fouls("p1", "Ana", 2, period) is None


def test_an_own_player_with_two_fouls_in_the_first_quarter_gets_a_warning_before_the_third_regression():
    from tests.builders import OWN, RIVAL, Match

    m = Match().lineup(OWN, ["p1", "p2"], at=0).lineup(RIVAL, ["r1"], at=0)
    m.foul(OWN, "p1", at=120, drawn_by="r1").foul(OWN, "p1", at=300, drawn_by="r1")
    [alert] = [a for a in m.evaluate() if a.id == "foul_trouble"]
    assert alert.severity == "warning" and alert.evidence["pf"] == 2      # #929 (2536159, A. Reyes): at least a warning, never info
    m.foul(OWN, "p1", at=420, drawn_by="r1")
    assert [a.evidence["pf"] for a in m.evaluate() if a.id == "foul_trouble"] == [3]       # each count is new: the 3rd one is said as before


def _five_fouls(at_fifth):
    from tests.builders import OWN, RIVAL, Match
    match = Match().lineup(OWN, ["a", "b", "c", "d", "e"]).lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"])
    for t in (100, 200, 300, 400):
        match.foul(OWN, "a", t)
    return match, match.foul(OWN, "a", at_fifth)


def test_a_real_match_with_five_fouls_of_one_player_alerts_the_fifth():
    match, _ = _five_fouls(500)
    fifth = [a for a in match.evaluate() if a.id == "foul_trouble" and a.evidence["pf"] == 5]
    assert len(fifth) == 1 and fifth[0].severity == "warning" and fifth[0].key.endswith(":5")


def test_the_fifth_foul_in_the_last_seconds_of_the_game_stays_quiet():
    match, _ = _five_fouls(2390)                  # 10 s before the end of the 4th quarter
    assert not [a for a in match.evaluate() if a.id == "foul_trouble" and a.evidence["pf"] == 5]
