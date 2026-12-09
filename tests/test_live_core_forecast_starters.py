"""#1299: a game whose feed does not write its starting fives (Universidad de León - Babieca, FBCYL) has no one on court until each player acts.

The package knows who usually starts (``starts`` of each player's baseline): while a team has not made a single substitution in the 1st period, the missing players of its
five are forecast from that, marked ``forecast`` so the app can tell a forecast from a fact.
"""
from src.live_core.forecast_starters import forecast_starters
from src.live_core.state import LiveGame
from tests.builders import OWN, RIVAL, Match

A = [f"a{i}" for i in range(1, 9)]
B = [f"b{i}" for i in range(1, 9)]


def _match() -> Match:
    """A match whose box lists both squads of eight (as the real documents do) and whose feed writes no starting five."""
    roster = {pid: (pid, OWN) for pid in A} | {pid: (pid, RIVAL) for pid in B}
    m = Match()
    m.game = LiveGame([(OWN, OWN), (RIVAL, RIVAL)], roster)
    return m


def _tables(squad, starts):
    return {pid: {"team_id": OWN if pid in A else RIVAL, "starts": n, "avg_min": 1200 - 10 * i} for i, (pid, n) in enumerate(zip(squad, starts))}


USUAL = _tables(A, [10, 10, 9, 9, 8, 2, 1, 0]) | _tables(B, [10, 10, 10, 9, 9, 1, 0, 0])


def _on(snap, team):
    return {pid for pid, p in snap["players"].items() if p["team_id"] == team and p["on_court"]}


def test_the_usual_five_is_forecast_for_the_players_the_feed_has_not_shown():
    m = _match().score(OWN, 2, at=30, player="a6")      # a6 is a bench player of the package, but she acts first: that is a fact
    snap = m.snapshot()
    forecast_starters(snap, USUAL)
    assert _on(snap, OWN) == {"a6", "a1", "a2", "a3", "a4"}
    assert snap["players"]["a6"].get("forecast") is not True
    assert all(snap["players"][p]["forecast"] is True for p in ("a1", "a2", "a3", "a4"))
    assert _on(snap, RIVAL) == {"b1", "b2", "b3", "b4", "b5"}      # no one of the rival has acted: the whole five is forecast


def test_a_five_that_the_feed_wrote_is_left_as_it_is():
    m = _match().lineup(OWN, ["a6", "a7", "a8", "a5", "a4"])
    snap = m.snapshot()
    forecast_starters(snap, USUAL)
    assert _on(snap, OWN) == {"a6", "a7", "a8", "a5", "a4"}
    assert not any(p.get("forecast") for p in snap["players"].values() if p["team_id"] == OWN)


def test_nothing_is_forecast_once_the_team_has_made_a_substitution():
    m = _match().score(OWN, 2, at=30, player="a1").substitution(OWN, "a1", "a7", at=120)
    snap = m.snapshot()
    forecast_starters(snap, USUAL)
    assert not any(p.get("forecast") for p in snap["players"].values() if p["team_id"] == OWN)


def test_nothing_is_forecast_after_the_first_period():
    m = _match().score(OWN, 2, at=700, player="a1")
    snap = m.snapshot()
    forecast_starters(snap, USUAL)
    assert not any(p.get("forecast") for p in snap["players"].values())


def test_a_package_without_starts_forecasts_nothing():
    snap = _match().score(OWN, 2, at=30, player="a1").snapshot()
    forecast_starters(snap, {pid: {k: v for k, v in b.items() if k != "starts"} for pid, b in USUAL.items()})
    assert _on(snap, OWN) == {"a1"}


def test_a_player_who_never_started_is_not_forecast():
    snap = _match().snapshot()
    forecast_starters(snap, _tables(A, [10, 10, 9, 0, 0, 0, 0, 0]))     # only three players with starts: three is all the package can say
    assert _on(snap, OWN) == {"a1", "a2", "a3"}


def test_nothing_is_forecast_once_a_player_has_come_on_after_the_tip_off_even_if_the_feed_lost_the_exit_regression():
    """Review of #1303: ``stints_done`` only counts exits; an entry at 120 s with no exit line is a substitution just the same."""
    m = _match().score(OWN, 2, at=30, player="a1").lineup(OWN, ["a7"], at=120)
    snap = m.snapshot()
    forecast_starters(snap, USUAL)
    assert not any(p.get("forecast") for p in snap["players"].values() if p["team_id"] == OWN)
