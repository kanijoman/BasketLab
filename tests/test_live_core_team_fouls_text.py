"""The foul shown under the scoreboard says the team fouls of the QUARTER, in every competition (#1346, feedback 0.12.0).

FEB wrote the team fouls of the whole game in the line and the FBCYL adapter a fixed 0: neither says when a team enters the bonus, which is what the staff watches."""
import pytest

from src.live_core.clock import period_start
from src.live_core.engine import LiveEngine
from src.live_core.fbcyl_adapter import from_streaming
from tests.builders import OWN, RIVAL, Match


def last_text(doc):
    return LiveEngine().update(doc)["last_event"]["text"]


def three_fouls_then_one_in_the_next_quarter():
    q2 = period_start(2)
    return (Match().foul(OWN, "p1", 100).foul(OWN, "p2", 200).foul(RIVAL, "r1", 250).foul(OWN, "p1", 300)
            .foul(OWN, "p3", q2 + 60))


@pytest.mark.parametrize("fouls_logged, expected", [(1, 1), (2, 2), (4, 3)])
def test_the_foul_says_the_team_fouls_of_its_quarter_and_not_the_game_ones(fouls_logged, expected):
    """FEB (the line carries the game count: here a fixed 1): the third foul of the team in the 1st quarter is a 3."""
    match = Match()
    for at, team, pid in [(100, OWN, "p1"), (200, OWN, "p2"), (250, RIVAL, "r1"), (300, OWN, "p1")][:fouls_logged]:
        match.foul(team, pid, at)
    text = last_text(match.document())
    assert f"Faltas de equipo en el cuarto: {expected})" in text and "Faltas de equipo: " not in text


def test_the_count_starts_again_in_the_next_quarter():
    text = last_text(three_fouls_then_one_in_the_next_quarter().document())
    assert "Faltas de equipo en el cuarto: 1)" in text


def streaming(moves):
    teams = [{"teamIdIntern": 1, "teamIdExtern": 10, "name": "A", "players": [], "data": {}}, {"teamIdIntern": 2, "teamIdExtern": 20, "name": "B", "players": [], "data": {}}]
    return from_streaming({"idMatchExtern": 1, "localId": 1, "visitId": 2, "period": 1, "matchTime": {"minute": 5, "second": 0}, "periodDurationList": [10, 10, 10, 10],
                           "moves": moves, "teams": teams})


def foul(actor, team, minute, second, period=1):
    return {"idTeam": team, "actorId": actor, "actorName": f"P {actor}", "idMove": 531, "move": "Falta", "period": period, "min": minute, "sec": second, "score": "0-0"}


def test_fbcyl_foul_says_the_team_fouls_of_the_quarter_and_not_a_fixed_zero_regression():
    """Factufix – Unileón: every foul said «Faltas de equipo: 0»."""
    doc = streaming([foul(7, 1, 9, 30), foul(8, 1, 8, 0), foul(9, 2, 7, 0), foul(7, 1, 6, 0)])
    assert "Faltas de equipo en el cuarto: 3)" in last_text(doc)
    doc = streaming([foul(7, 1, 9, 30), foul(9, 2, 7, 0)])
    assert "Faltas de equipo en el cuarto: 1)" in last_text(doc)           # the rival's first: each team counts its own


def test_a_line_that_is_not_a_foul_is_left_as_it_is():
    match = Match().foul(OWN, "p1", 100).score(OWN, 2, at=120)
    assert "Faltas de equipo" not in last_text(match.document())


def test_in_overtime_it_counts_the_ones_of_the_4th_quarter_too():
    """The ones that decide the bonus (FIBA 42.1.3, #1441): neither the overtime alone nor the quarters before."""
    match = Match().foul(OWN, "p1", period_start(3) + 30).foul(OWN, "p1", period_start(4) + 30).foul(OWN, "p1", period_start(5) + 30)
    assert "Faltas de equipo desde el 4.º cuarto: 2)" in last_text(match.document())


def test_a_foul_that_does_not_count_for_the_bonus_says_the_ones_that_do_regression():
    """It kept the count of the feed, which is the one of the whole game."""
    text = last_text(Match().foul(OWN, "p1", 100).foul(OWN, "p2", 200, kind="disqualified").document())
    assert "Faltas de equipo en el cuarto: 1)" in text
