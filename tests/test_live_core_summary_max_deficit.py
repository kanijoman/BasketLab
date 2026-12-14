"""«Parcial en contra: -12» at the end of a quarter that closed -10 (feedback 0.12.0, #1348; Baloncesto Femenino León – Joventut Badalona, match 2524536).

The key is the biggest fall of the net score inside the quarter, and León did go -12 (5-17 at 3:52) before getting back to 10-20: the staff read the «parcial» as the result of the quarter.
When the quarter closed better than that fall, the key says it was the deepest point and where the quarter ended."""
from tests.builders import OWN, RIVAL, Match


def clock(text: str) -> int:
    """Game second of a clock remaining in the 1st quarter, ``"09:36"``."""
    minutes, seconds = text.split(":")
    return 600 - (int(minutes) * 60 + int(seconds))


# the scoring of the 1st quarter of the real match, in order: (clock remaining, team, points)
Q1_LEON_JOVENTUT = [("09:36", RIVAL, 2), ("08:18", RIVAL, 2), ("07:50", RIVAL, 1), ("07:35", OWN, 3), ("07:19", RIVAL, 1), ("07:19", RIVAL, 2), ("07:19", RIVAL, 2),
                    ("06:50", OWN, 2), ("06:26", RIVAL, 3), ("05:59", RIVAL, 2), ("03:52", RIVAL, 2), ("03:09", OWN, 2), ("01:59", OWN, 1), ("00:34", OWN, 2), ("00:08", RIVAL, 3)]


def end_of_first_quarter(scoring):
    match = Match()
    for remaining, team, points in scoring:
        match.score(team, points, at=clock(remaining))
    return match.period_end(1)


def summary_message(match):
    [alert] = [a for a in match.evaluate() if a.id == "period_summary"]
    return alert.message


def test_a_quarter_that_closed_better_than_its_deepest_point_says_both_regression():
    message = summary_message(end_of_first_quarter(Q1_LEON_JOVENTUT))
    assert "10-20 (-10)" in message                                           # the result of the quarter
    assert "Llegó a ir -12 (de +0 a -12, en el 1.er cuarto del 10:00 al 3:52) y acabó en -10" in message
    assert "Parcial en contra: -12" not in message


def test_a_quarter_that_closed_on_its_deepest_point_keeps_the_conceded_run():
    message = summary_message(end_of_first_quarter([("09:00", OWN, 2), ("08:00", RIVAL, 3), ("07:00", RIVAL, 3), ("06:00", RIVAL, 3), ("05:00", RIVAL, 2)]))
    assert "Parcial en contra: -11 (de +2 a -9, en el 1.er cuarto del 9:00 al 5:00)" in message


def test_a_lead_that_shrank_and_was_not_lost_says_where_the_quarter_ended():
    message = summary_message(end_of_first_quarter([("09:00", OWN, 3), ("08:30", OWN, 3), ("08:00", OWN, 3), ("07:30", OWN, 3), ("06:00", RIVAL, 3), ("05:30", RIVAL, 3), ("05:00", RIVAL, 3), ("04:30", RIVAL, 3), ("02:00", OWN, 2)]))
    assert "Parcial en contra: -12 (de +12 a +0" in message and "; acabó en +2" in message         # never «llegó a ir -9»: the team was not behind
