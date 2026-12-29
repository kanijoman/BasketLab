"""The alerts do not contradict each other (feedback 0.4.0, #568): «subir el ritmo» and then «bajar el ritmo», «mantener el quinteto» and then «sacar a la jugadora».

A pattern for any rule, not a patch for a pair of them: some alerts take a STANCE on a topic of the game (``coherence.stances_of``: pace up/down, rotation keep/change, a player rest/play). A new alert whose stance is the opposite
of one said a short while ago (``conflict_window_s``) waits unless it is more severe than that one, and when it goes ahead it says that it changes what was said.
"""
import pytest

from src.live_core import advice as advice_module
from src.live_core.advice import Advice, AdviceEngine
from src.live_core.coherence import Coherence, stances_of
from src.live_core.config import RuleConfig
from tests.builders import OWN, RIVAL, snap


def pace(direction, severity="info", key=None):
    return Advice(key=key or f"pace:{direction}", id="pace_control", severity=severity, category="gestion", message=f"{direction.capitalize()} el ritmo.", evidence={"direction": direction})


def keep(key="own_run:1", severity="info"):
    return Advice(key=key, id="own_run", severity=severity, category="gestion", message="Parcial a favor. No romper el quinteto.", evidence={})


def change(key="fatigue:p1", severity="warning"):
    return Advice(key=key, id="fatigue_high", severity=severity, category="rotacion", message="Ana: riesgo de fatiga alto.", evidence={"player_id": "p1"})


def comes_back(pid="p1", severity="warning"):
    return Advice(key=f"key_bench:{pid}", id="own_key_bench", severity=severity, category="descanso", message=f"{pid} lleva 1:00 en el banquillo.", evidence={"player_id": pid})


def run(monkeypatch, steps):
    """``steps``: (elapsed, [advices the rules give at that moment]); returns what the engine says at each one."""
    queue = {}
    monkeypatch.setattr(advice_module, "RULES", [("fake", lambda s, ctx: queue.get(s["elapsed"], []))])
    engine = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, config=RuleConfig())
    said = []
    for elapsed, advices in steps:
        queue[elapsed] = advices
        said.append([a.key for a in engine.evaluate(snap(elapsed=elapsed))])
    return said, engine


def test_an_opposite_stance_on_the_same_topic_waits_while_the_first_one_is_recent_regression(monkeypatch):
    said, _ = run(monkeypatch, [(2000, [pace("up")]), (2100, [pace("down")])])
    assert said == [["pace:up"], []]


def test_it_goes_ahead_once_the_window_has_passed(monkeypatch):
    window = RuleConfig().conflict_window_s
    said, _ = run(monkeypatch, [(2000, [pace("up")]), (2000 + window + 10, [pace("down")])])
    assert said == [["pace:up"], ["pace:down"]]


def test_the_same_stance_again_and_other_topics_are_not_held_back(monkeypatch):
    said, _ = run(monkeypatch, [(2000, [pace("up", key="pace:up:1")]), (2060, [pace("up", key="pace:up:2")]), (2070, [change()])])
    assert said == [["pace:up:1"], ["pace:up:2"], ["fatigue:p1"]]


def test_a_more_severe_alert_goes_ahead_and_says_it_changes_what_was_said(monkeypatch):
    queue = {}
    monkeypatch.setattr(advice_module, "RULES", [("fake", lambda s, ctx: queue.get(s["elapsed"], []))])
    engine = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, config=RuleConfig())
    queue[2000] = [keep()]
    engine.evaluate(snap(elapsed=2000))
    queue[2050] = [change()]
    [alert] = engine.evaluate(snap(elapsed=2050))
    assert alert.key == "fatigue:p1" and "Cambia lo dicho antes" in alert.message and "mantener el quinteto" in alert.message


def test_what_was_withheld_is_not_lost_it_is_said_when_the_window_is_over(monkeypatch):
    window = RuleConfig().conflict_window_s
    said, _ = run(monkeypatch, [(2000, [pace("up")]), (2050, [pace("down")]), (2000 + window + 10, [pace("down")])])
    assert said == [["pace:up"], [], ["pace:down"]]


def after(said, at, advice, now):
    """What the engine says of ``advice`` at second ``now`` when it has said ``said`` at second ``at``; None if it waits."""
    memory = Coherence()
    memory.said(said, at)
    return memory.check(advice, now, RuleConfig().conflict_window_s)


def test_who_was_told_to_rest_is_not_told_to_come_back_a_moment_later():
    """#1449: «X: riesgo de fatiga, valorar descanso» and two minutes later «X, jugadora clave, lleva 1:00 en el banquillo». Another player may come back.
    Played with the rules of the engine in ``test_live_core_key_bench.py``."""
    assert after(change(), 2000, comes_back(), now=2120) is None
    assert after(change(), 2000, comes_back("p2"), now=2120) == comes_back("p2")
    assert after(change(), 2000, comes_back(), now=2000 + RuleConfig().conflict_window_s) == comes_back()


def test_nor_the_other_way_round():
    assert after(comes_back(), 2120, change(), now=2300) is None


def test_over_a_milder_advice_on_the_same_player_it_says_it_changes_it():
    """The fatigue of somebody on a streak is only information (``rules_rotation``)."""
    alert = after(change(severity="info"), 2000, comes_back(), now=2120)
    assert alert.message.endswith("Cambia lo dicho antes (4.º cuarto 6:40): entonces se aconsejó darle descanso.")


@pytest.mark.parametrize("advice, expected", [
    (pace("up"), [("pace", "up")]), (pace("down"), [("pace", "down")]),
    (Advice("w", "win_flip", "warning", "probabilidad", "x", {"lever": "pace", "lever_direction": "down"}), [("pace", "down")]),
    (Advice("w", "win_flip", "warning", "probabilidad", "x", {"lever": "tov"}), []),
    (keep(), [("rotation", "keep")]), (change(), [("rotation", "change"), ("player:p1", "rest")]),
    (comes_back(), [("rotation", "change"), ("player:p1", "play")]),
    (Advice("l", "lineup_net", "info", "rotacion", "x", {}), []), (Advice("p", "player_plus_minus", "info", "rotacion", "x", {"player_id": "p1"}), []),          # facts, not advice (#1450, #1456)
    (Advice("t", "timeout_followup", "info", "gestion", "x", {"worked": True}), [("rotation", "keep")]),
    (Advice("t", "timeout_followup", "info", "gestion", "x", {"worked": False}), []),
    (Advice("f", "foul_trouble", "warning", "faltas", "x", {}), []),
])
def test_which_alerts_take_a_stance(advice, expected):
    assert [(topic, way) for topic, way, _ in stances_of(advice)] == expected
