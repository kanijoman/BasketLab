"""The rival's key player leaves the court and comes back with fouls: V1 (issues #244, #1445 and #1456).

Who is key is the weight of ``live_core.key_players`` among the ones who play today, as in our own team (agreed with the user on 29/12/2026). The first definition, minutes x points of the whole
roster, chose somebody who did not play in 12 % of the games of the archive, and the player of the weight makes more of what is left of the game at any moment of it
(docs/evaluaciones/2026-12-29_jugadora-clave.md). She can change during the match, so who was on court is remembered for the whole team: an exit is told when it happens or never.
"""
import pytest

from src.live_core.config import RuleConfig
from tests.builders import OWN, RIVAL, Match
from tests.test_live_core_key_players import FIVE, REBOUNDER, SEASON

OURS = ("p1", "p2", "p3", "p4", "p5")


def rivals(five=FIVE, scorers=None, until=1500, fouls=0, who="g1"):
    """A game with the rival's ``five`` on court in which ``scorers`` (all the five alike) have made its baskets, up to ``until``; ``who`` has ``fouls``."""
    match = Match().lineup(RIVAL, five).lineup(OWN, OURS)
    for i, pid in enumerate(2 * tuple(scorers or five)):
        match.score(RIVAL, 2, at=100 + 20 * i, player=pid).score(OWN, 2, at=110 + 20 * i, player="p1")
    for i in range(fouls):
        match.foul(RIVAL, who, at=700 + 100 * i, drawn_by="p1")
    return go_on(match, until)


def go_on(match, at):
    """A play after a stoppage: the engine waits for it to talk about who is on court."""
    return match.miss(OWN, at=at, player="p1").rebound(OWN, at=at + 1, player="p2")


def seated(match, who="g1", into="g2", at=1510):
    return go_on(match.substitution(RIVAL, who, into, at=at), at + 10)


def back(match, who="g1", out="g2", at=1600):
    return go_on(match.substitution(RIVAL, out, who, at=at), at + 10)


def said(engine, match):
    return [a for a in engine.evaluate(match.snapshot()) if a.id in ("rival_star_out", "rival_star_back")]


def star_engine(match, season=SEASON, gender="F", **config):
    return match.engine(rival_baselines=season, config=RuleConfig(gender=gender, **config))


def leaves(who, into="g2", season=SEASON, **kw):
    """What is said when ``who`` sits down in that game (nothing had been said before)."""
    match = rivals(**kw)
    engine = star_engine(match, season)
    assert said(engine, match) == []
    return said(engine, seated(match, who, into))


def test_when_she_sits_down_it_is_the_moment_to_press_and_it_is_said_once():
    match = rivals()
    engine = star_engine(match)
    assert said(engine, match) == []
    [alert] = said(engine, seated(match))
    assert (alert.id, alert.severity, alert.category) == ("rival_star_out", "info", "rival")
    assert alert.message == "g1, su jugadora clave, sale a banquillo." and [p["message"] for p in alert.proposal] == ["Apretar mientras g1 descansa"]
    assert said(engine, go_on(match, 1560)) == []


def test_nobody_else_is_the_star():
    assert [leaves(pid) for pid in ("w1", "b1", "d1")] == [[], [], []]


def test_the_star_is_who_weighs_most_not_who_scores_most():
    """b1 makes 8 points a game and g1 14: with twice the valuation of anybody else she is the one they lean on."""
    assert [a.evidence["player_id"] for a in leaves("b1", "b2", season=REBOUNDER)] == ["b1"]
    assert leaves("g1", season=REBOUNDER) == []


def test_if_the_best_one_does_not_play_today_it_is_the_next_one():
    [alert] = leaves("w1", five=("g2", "w1", "b1", "d1", "w2"), into="g3")                    # g1 is not here
    assert alert.evidence["player_id"] == "w1"


def test_whoever_carries_the_team_today_becomes_the_star_and_the_other_one_is_no_longer_told():
    """w1 makes three of every five points and g1 none: after 25 minutes she is the one to watch."""
    tonight = dict(scorers=("w1", "w1", "w1", "b1", "d1"))
    assert [a.evidence["player_id"] for a in leaves("w1", **tonight)] == ["w1"]
    assert leaves("g1", **tonight) == []


def test_in_the_first_minutes_a_streak_does_not_make_a_star():
    match = rivals(scorers=("w2",) * 5, until=320)
    engine = star_engine(match)
    said(engine, match)
    [alert] = said(engine, go_on(match.substitution(RIVAL, "g1", "g2", at=330).substitution(RIVAL, "w2", "g3", at=330), 340))
    assert alert.evidence["player_id"] == "g1"


def test_an_exit_is_said_when_it_happens_or_never():
    """w1 has made the only two baskets and is the star; g1, the one of the season, sits down (nothing is said) and is the star again, seated, when the others score."""
    match = rivals(scorers=("w1",), until=1500)
    engine = star_engine(match)
    assert said(engine, match) == []
    assert said(engine, seated(match)) == []
    for i in range(18):
        match.score(RIVAL, 3, at=1530 + 20 * i, player=("b1", "d1", "w2", "g2")[i % 4]).score(OWN, 2, at=1540 + 20 * i, player="p1")
    assert said(engine, match) == []                                                          # her exit was six minutes ago
    assert said(engine, back(match, at=1900)) == []
    [alert] = said(engine, seated(match, at=2000))                                            # this one is new
    assert alert.evidence["player_id"] == "g1"


@pytest.mark.parametrize("fouls, told", [(2, False), (3, True)])
def test_if_she_comes_back_with_fouls_it_says_to_attack_her(fouls, told):
    match = rivals(fouls=fouls)
    engine = star_engine(match)
    said(engine, match)
    assert said(engine, seated(match))
    returns = said(engine, back(match))
    assert [(a.id, a.severity, a.message) for a in returns] == ([("rival_star_back", "warning", "g1, su jugadora clave, vuelve a pista con 3 faltas: atacarla desde el primer ataque.")] if told else [])
    assert all(p["player_id"] == "g1" for a in returns for p in a.proposal)


def test_each_exit_is_a_new_alert():
    match = rivals()
    engine = star_engine(match)
    said(engine, match)
    [first] = said(engine, seated(match))
    assert said(engine, back(match)) == []
    [again] = said(engine, seated(match, at=1700))
    assert first.key != again.key


def test_in_a_basic_scoresheet_the_valuation_does_not_choose_her():
    """FBCYL without rebounds or assists: the package says it (its rates)."""
    basic = {pid: {**row, "rates": {"orb40": 0.0, "drb40": 0.0}} for pid, row in REBOUNDER.items()}
    match = Match().lineup(RIVAL, FIVE).lineup(OWN, OURS).score(RIVAL, 2, at=100, player="g1").miss(OWN, at=1500)
    engine = star_engine(match, basic)
    assert said(engine, match) == []
    out = match.substitution(RIVAL, "g1", "g2", at=1510).substitution(RIVAL, "b1", "b2", at=1510).miss(OWN, at=1520)
    assert [a.evidence["player_id"] for a in said(engine, out)] == ["g1"]


def test_without_the_season_of_the_rival_nobody_is_key():
    assert leaves("g1", season={}) == []


def test_it_can_be_switched_off():
    match = rivals()
    engine = star_engine(match, rules_off=("rival_star_bench",))
    said(engine, match)
    assert said(engine, seated(match)) == []
