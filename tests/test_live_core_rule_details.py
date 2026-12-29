"""Small defects of the rules, found reading the alerts they say in the games of the archive (issue #1445). Every scenario is played with ``Match``.

* A player out by sanction (two technicals, two flagrant fouls...) has fewer than five fouls: 65 of 2,138 FEB games have one. The recommender proposed her as a swap, her own bench read «3 faltas personales.
  Valorar cambio» and the rival's, «atacar». And of the rival's key player who is out, that she rests: in 13 % of the teams one of the three best scorers does not finish the game.
* A drought told at 4:00 was never critical at 6:00, and its causes counted the basket before it («tiro propio 1/12»).
* A long run proposed a timeout with none left.
* The runs and the players on a streak said «en los últimos 5 min» of a quarter that had 0:50: the window is cut at its start (#515).
* «(0 canastas seguidas)», «Dos rivales con 3 o más faltas» with five names.
"""
import re

import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.config import RuleConfig
from src.live_core.recommender import Recommender
from tests.builders import OWN, RIVAL, Match, by_id
from tests.live_helpers import TABLE

RIVALS = ["r1", "r2", "r3", "r4", "r5"]


def alerts(match, advice_id, **kw):
    return by_id(match.evaluate(**kw), advice_id)


# -- who is out by sanction ------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sanctions, proposed", [
    (("technical", "technical"), False), (("flagrant", "technical"), False), (("disqualifying",), False), (("technical", "technical_2"), True), (("disruptive", "personal"), True),
])
def test_who_is_out_by_sanction_is_never_proposed_as_a_swap_regression(sanctions, proposed):
    match = Match().lineup(OWN, ["g1", "w1", "w2", "b2", "g3"])
    for i, kind in enumerate(sanctions):
        match.foul(OWN, "b2", at=100 + 20 * i, kind=kind)
    match.substitution(OWN, "b2", "b1", at=200).score(OWN, 2, at=1300, player="b1")
    swaps = Recommender(OWN, TABLE).suggest_swaps(match.snapshot(), "b1")
    assert ("b2" in [s["in_id"] for s in swaps]) == proposed


@pytest.mark.parametrize("gender, word", [("F", "descalificada"), ("M", "descalificado"), ("", "descalificado")])
@pytest.mark.parametrize("before", [0, 1, 2])
def test_an_own_player_out_by_sanction_is_told_as_out_regression(before, gender, word):
    """With 2, 3 or 4 fouls it said «ojo con la siguiente», «valorar cambio» and «a una de la eliminación»."""
    match = Match()
    for i in range(before):
        match.foul(OWN, "p1", at=60 + 20 * i)
    match.foul(OWN, "p1", at=200, kind="technical").foul(OWN, "p1", at=220, kind="technical")
    [alert] = alerts(match, "foul_trouble", config=RuleConfig(gender=gender))
    assert (alert.message, alert.severity) == (f"p1: {word}. Reorganizar el quinteto.", "warning")


def test_a_rival_out_by_sanction_is_nobody_to_attack_regression():
    match = Match().foul(RIVAL, "r1", at=100).foul(RIVAL, "r1", at=120, kind="technical")
    assert alerts(match, "rival_foul_trouble")
    assert not alerts(match.foul(RIVAL, "r1", at=140, kind="technical"), "rival_foul_trouble")


def fouled(team, players, each=3):
    """``players`` of ``team`` on court, with ``each`` fouls in the 3rd quarter."""
    match = Match().lineup(team, RIVALS)
    for n in range(each):
        for i, player in enumerate(players):
            match.foul(team, player, at=1300 + 50 * n + 5 * i)
    return match


def test_a_rival_who_is_out_makes_no_pair_to_attack_regression():
    """The substitution comes some lines after the foul: for a while she is still on court."""
    match = fouled(RIVAL, ["r1", "r2"])
    assert alerts(match, "rival_foul_pair")
    assert not alerts(match.foul(RIVAL, "r2", at=1440, kind="technical").foul(RIVAL, "r2", at=1450, kind="technical"), "rival_foul_pair")


@pytest.mark.parametrize("kinds, said", [(("personal", "technical"), True), (("technical", "technical"), False)])
def test_a_key_player_out_by_sanction_does_not_defend_without_risk_regression(kinds, said):
    match = Match().lineup(OWN, ["p1", "p2", "p3", "p4", "p5"]).score(OWN, 2, at=100).foul(OWN, "p1", at=200).foul(OWN, "p1", at=300)
    for i, kind in enumerate(kinds):
        match.foul(OWN, "p1", at=2300 + 10 * i, kind=kind)
    assert bool(alerts(match, "key_fouls_close", baselines={"p1": {"name": "p1", "avg_min": 1700}})) == said


@pytest.mark.parametrize("fouls, out", [(("personal",) * 5, True), (("technical", "technical"), True), (("personal",) * 4, False)])
def test_the_key_rival_who_is_out_does_not_rest_regression(fouls, out):
    match = Match().lineup(RIVAL, RIVALS)
    for i, kind in enumerate(fouls):
        match.foul(RIVAL, "r1", at=1300 + 20 * i, kind=kind)
    engine = match.engine(rival_baselines={"r1": {"name": "r1", "avg_min": 1500, "impact40": {"pts": 24.0, "orb": 1.5, "stl": 1.4, "ast": 3.5, "fg3m": 1.7, "fta": 3.5}}})
    engine.evaluate(match.snapshot())
    [alert] = by_id(engine.evaluate(match.substitution(RIVAL, "r1", "r6", at=1500).snapshot()), "rival_star_out")
    said = alert.message + alert.proposal[0]["message"]
    assert ("fuera del partido" in said) == out and ("descansa" in said) == ("banquillo" in said) == (not out)


# -- droughts and runs -----------------------------------------------------------------------------------------------------------------------------------

def dry(until):
    """We score at 1:40 and miss every 20 seconds from there, up to the second ``until``."""
    match = Match().score(OWN, 2, at=100)
    for at in range(120, until + 1, 20):
        match.miss(OWN, at=at).rebound(RIVAL, at=at)
    return match


def test_a_drought_that_goes_on_is_critical_after_the_warning_regression():
    engine = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL)
    said = [(a.severity, a.evidence["gap_s"]) for until in range(300, 600, 20) for a in by_id(engine.evaluate(dry(until).snapshot()), "own_drought")]
    assert said == [("warning", 240), ("critical", 360)]


def test_the_basket_before_a_drought_is_not_of_the_drought_regression():
    [alert] = alerts(dry(340), "own_drought")
    assert "tiro propio 0/12" in alert.message


@pytest.mark.parametrize("timeouts, kinds", [((610, 630), ["tactic"]), ((610,), ["timeout"])])
def test_a_long_run_proposes_a_timeout_only_if_there_is_one_left_regression(timeouts, kinds):
    match = Match()
    for at in timeouts:
        match.timeout(OWN, at=at)
    for at in (760, 800, 840, 880, 920):
        match.score(RIVAL, 2, at=at)
    [alert] = alerts(match, "long_run")
    assert [p["type"] for p in alert.proposal] == kinds


@pytest.mark.parametrize("advice_id, scorer, whole", [
    ("rival_run", RIVAL, "en los últimos 2:30"), ("own_run", OWN, "en los últimos 2:30"), ("long_run", RIVAL, "en los últimos 5 min"),
    ("rival_hot_run", RIVAL, "en los últimos 3 min"), ("own_hot_player", OWN, "en los últimos 3 min"),
])
@pytest.mark.parametrize("start, young", [(600, "en lo que va de cuarto (0:50"), (2400, "en lo que va de prórroga (0:50"), (900, None)])
def test_a_window_says_only_what_the_quarter_has_had_regression(advice_id, scorer, whole, start, young):
    match = Match()
    for i in range(5):
        match.score(scorer, 2, at=start + 10 * (i + 1))
    [alert] = alerts(match, advice_id)
    assert (young or whole) in alert.message


# -- counts in words -------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("baskets, missed, row", [((3, 2, 2), True, None), ((3, 2, 2), False, "3 canastas seguidas"), ((2, 2, 2), False, "3 canastas seguidas")])
def test_a_streak_tells_the_baskets_in_a_row_only_when_there_are_regression(baskets, missed, row):
    match = Match()
    for i, points in enumerate(baskets):
        match.score(RIVAL, points, at=1300 + 20 * i)
    if missed:
        match.miss(RIVAL, at=1380)
    [alert] = alerts(match, "rival_hot_run")
    assert re.findall(r"\d+ canastas? seguidas?", alert.message) == ([row] if row else [])


@pytest.mark.parametrize("start, said", [(600, "en lo que va de cuarto (0:50; 5 pérdidas (5 de p1))"), (900, "en los últimos 2:30 (5 pérdidas (5 de p1))")])
def test_the_causes_of_a_run_share_the_parentheses_of_its_window(start, said):
    match = Match()
    for i in range(5):
        match.score(RIVAL, 2, at=start + 10 * (i + 1)).turnover(OWN, at=start + 10 * (i + 1), player="p1")
    [alert] = alerts(match, "rival_run")
    assert alert.message == f"Parcial de 0-10 en contra {said}."


@pytest.mark.parametrize("players, count", [(2, "Dos"), (3, "Tres"), (4, "Cuatro"), (5, "Cinco")])
def test_the_rivals_with_fouls_are_as_many_as_their_names_regression(players, count):
    [alert] = alerts(fouled(RIVAL, RIVALS[:players]), "rival_foul_pair")
    assert alert.message == f"{count} rivales con 3 o más faltas en pista ({', '.join(RIVALS[:players])})."
