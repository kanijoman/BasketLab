"""The review of a timeout, own or rival: why it was called (what happened in the 2 minutes before) and whether it worked (the 2 minutes after).

Asked by the staff on 23/10/2026: un aviso de tiempo muerto (nuestro o rival) con un breve análisis de los 2 minutos anteriores/posteriores (¿por fatiga?, ¿para cortar un
parcial?, ¿para preparar una jugada?), con cambios, defensas alternativas, lo que ha ido bien y mal.
"""
import pytest

from src.live_core.advice import RULES, AdviceEngine
from src.live_core.config import RULE_IDS, RuleConfig
from src.live_core.engine import LiveEngine
from tests.builders import OWN, RIVAL, Match, _player, pad_to_score, snap


def pts(team, t, value=2):
    return [t, team, "pts", value, "p1" if team == OWN else "r1"]


def shot(team, t, made, kind="fg2"):
    return [t, team, kind, 1 if made else 0, "p1" if team == OWN else "r1"]


def tov(team, t):
    return [t, team, "tov", 1, "p1" if team == OWN else "r1"]


def at(elapsed, log, own_timeouts=(), rival_timeouts=(), players=None, period=2, remaining=None, score=None):
    """A snapshot at ``elapsed`` with the given log and timeouts (the timeouts are also written in the log, as the engine does)."""
    log = list(log) + [[t, OWN, "timeout", 1, None] for t in own_timeouts] + [[t, RIVAL, "timeout", 1, None] for t in rival_timeouts]
    s = snap(elapsed=elapsed, period=period, log=log, players=players or {})
    s["remaining"] = remaining if remaining is not None else max(0, period * 600 - elapsed)
    s["teams"][OWN]["timeouts"] = list(own_timeouts)
    s["teams"][RIVAL]["timeouts"] = list(rival_timeouts)
    if score:
        s["score"] = score
        s["log"] = pad_to_score(s["log"], score)
    return s


def engine(**kw):
    return AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, **kw)


def by_id(alerts, alert_id):
    return [a for a in alerts if a.id == alert_id]


RIVAL_RUN = [pts(RIVAL, 660), pts(RIVAL, 690, 3), pts(RIVAL, 720, 2), pts(RIVAL, 750, 2)]      # 0-9 against in the 2 minutes before the timeout at 1200 (2nd quarter, 10:00 played)
OWN_RUN = [pts(OWN, 660), pts(OWN, 690, 3), pts(OWN, 720, 2), pts(OWN, 750, 2)]
T = 760


def review(snapshot, eng=None):
    return by_id((eng or engine()).evaluate(snapshot), "timeout_review")


def followup(snapshot, eng=None):
    return by_id((eng or engine()).evaluate(snapshot), "timeout_followup")


def test_the_rules_are_registered_and_can_be_switched_off():
    for rule_id in ("timeout_review", "timeout_followup"):
        assert rule_id in RULE_IDS and rule_id in [rid for rid, _ in RULES]
    off = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, config=RuleConfig(rules_off=("timeout_review",)))
    assert not by_id(off.evaluate(at(T + 10, RIVAL_RUN, own_timeouts=[T])), "timeout_review")


# --- why it was called: the 2 minutes before -------------------------------------------------------------------------

def test_an_own_timeout_after_a_rival_run_is_to_stop_it_and_says_the_run():
    [alert] = review(at(T + 10, RIVAL_RUN, own_timeouts=[T], score={OWN: 20, RIVAL: 30}))
    assert alert.severity == "info" and alert.category == "gestion" and alert.evidence["reason"] == "run"
    assert "Tiempo muerto propio" in alert.message and "cortar el parcial" in alert.message and "0-9" in alert.message
    assert alert.evidence["team_id"] == OWN and alert.evidence["net"] == -9


def test_a_rival_timeout_after_our_run_is_to_stop_ours():
    [alert] = review(at(T + 10, OWN_RUN, rival_timeouts=[T]))
    assert "Tiempo muerto del rival" in alert.message and "cortar nuestro parcial" in alert.message and "9-0" in alert.message
    assert alert.evidence["reason"] == "run" and alert.evidence["team_id"] == RIVAL


@pytest.mark.parametrize("timeouts, who", [({"own_timeouts": [T]}, OWN), ({"rival_timeouts": [T]}, RIVAL)])
def test_three_turnovers_without_a_run_are_the_reason(timeouts, who):
    log = [tov(who, 660), tov(who, 690), tov(who, 720), pts(OWN, 700), pts(RIVAL, 730)]
    [alert] = review(at(T + 10, log, **timeouts))
    assert alert.evidence["reason"] == "turnovers" and "3 pérdidas" in alert.message


def test_a_drought_is_the_reason_when_the_team_has_not_scored_for_a_minute_and_a_half():
    log = [pts(OWN, 560), pts(RIVAL, 660), pts(RIVAL, 710)]            # we scored last at 16:40: 200 s without scoring, and the rival run is only -4
    [alert] = review(at(T + 10, log, own_timeouts=[T]))
    assert alert.evidence["reason"] == "drought" and "sin anotar" in alert.message


def test_fatigue_is_the_reason_and_the_tired_players_are_named_with_a_rotation():
    players = {"p1": _player("Ana", OWN, stint=900, minutes=1500), "p2": _player("Bea", OWN, stint=60, minutes=300)}
    log = [pts(OWN, 670), pts(RIVAL, 700), pts(OWN, 730), pts(RIVAL, 750)]
    [alert] = review(at(T + 10, log, own_timeouts=[T], players=players))
    assert alert.evidence["reason"] == "fatigue" and "Ana" in alert.message and "Bea" not in alert.message
    assert any(p["type"] == "tactic" and "Ana" in p["message"] for p in alert.proposal)


@pytest.mark.parametrize("called_by", ["own", "rival"])
def test_fouls_are_never_the_reason_of_a_timeout_whoever_has_them_regression(called_by):
    """Oses - Joventut (feedback 0.4.0, #563): the review named the personal fouls as the cause of a timeout. A foul is not why a coach stops the game."""
    players = {"p1": _player("Ana", OWN, pf=4, stint=100, minutes=500), "r1": _player("Rita", RIVAL, pf=5, stint=100, minutes=500)}
    log = [pts(OWN, 670), pts(RIVAL, 700), pts(OWN, 730), pts(RIVAL, 750)]
    timeouts = {"own_timeouts": [T]} if called_by == "own" else {"rival_timeouts": [T]}
    [alert] = review(at(T + 10, log, players=players, **timeouts))
    assert alert.evidence["reason"] != "fouls"
    assert "falta" not in alert.message.lower() and not any("Ana" in p["message"] or "Rita" in p["message"] for p in alert.proposal)


def _made(team, t, kind="fg2"):
    return [shot(team, t, True, kind), pts(team, t, 3 if kind == "fg3" else 2)]


def test_a_rival_that_scores_everything_is_the_reason_of_our_timeout_regression():
    """Unicaja - León (feedback 0.4.0, #565): we were 7 down and the rival had scored its last 3 attacks, but the review said «sin motivo claro»."""
    log = [e for t in (660, 700, 750) for e in _made(RIVAL, t)] + _made(OWN, 680) + [shot(OWN, 720, False)]
    [alert] = review(at(T + 10, log, own_timeouts=[T]))
    assert alert.evidence["reason"] == "rival_scoring"
    assert "3 canastas del rival en 3 tiros" in alert.message


def test_the_rival_that_calls_a_timeout_after_our_good_attack_is_told_that_way():
    log = [e for t in (660, 700, 750) for e in _made(OWN, t)] + _made(RIVAL, 680) + [shot(RIVAL, 720, False)]
    [alert] = review(at(T + 10, log, rival_timeouts=[T]))
    assert alert.evidence["reason"] == "rival_scoring" and "nuestro acierto (3 canastas en 3 tiros)" in alert.message


def test_a_team_that_is_clearly_behind_calls_the_timeout_because_of_the_score_when_the_window_says_nothing_else():
    log = [pts(RIVAL, 100 + 10 * i) for i in range(4)] + [pts(OWN, 670), pts(RIVAL, 700), pts(OWN, 730), pts(RIVAL, 750)]          # -8 for us over the game, even in the last two minutes
    [alert] = review(at(T + 10, log, own_timeouts=[T]))
    assert alert.evidence["reason"] == "deficit" and "con el marcador en contra (-8)" in alert.message


def test_a_timeout_at_the_end_of_a_period_is_to_prepare_the_last_possession():
    log = [pts(OWN, 1100), pts(RIVAL, 1130), pts(OWN, 1160), pts(RIVAL, 1170)]
    [alert] = review(at(1175, log, own_timeouts=[1170], remaining=25))
    assert alert.evidence["reason"] == "last_possession" and "última posesión" in alert.message


def test_without_a_clear_reason_it_says_so_and_still_offers_the_analysis():
    log = [pts(OWN, 670), pts(RIVAL, 700), pts(OWN, 730), pts(RIVAL, 750)]
    [alert] = review(at(T + 10, log, own_timeouts=[T]))
    assert alert.evidence["reason"] == "none" and "descanso o preparar una jugada" in alert.message
    assert alert.proposal


# --- what went well and badly --------------------------------------------------------------------------------------

def test_it_says_what_went_well_and_what_went_badly_in_the_two_minutes():
    log = [shot(OWN, 650 + 10 * i, True) for i in range(6)] + [pts(OWN, 650 + 10 * i) for i in range(6)] \
        + [tov(RIVAL, 660), tov(RIVAL, 680), tov(RIVAL, 700), tov(OWN, 720), tov(OWN, 730), tov(OWN, 740)]
    [alert] = review(at(T + 10, log, own_timeouts=[T], score={OWN: 30, RIVAL: 20}))
    assert "Ha ido bien" in alert.message and "3 pérdidas del rival" in alert.message
    assert "Ha ido mal" in alert.message and "3 pérdidas propias" in alert.message
    assert alert.evidence["well"] and alert.evidence["bad"]


# --- proposals ---------------------------------------------------------------------------------------------------

def test_a_run_comes_with_an_alternative_defence_for_its_cause():
    log = [pts(RIVAL, 660, 3), pts(RIVAL, 690, 3), pts(RIVAL, 720, 3), shot(RIVAL, 660, True, "fg3"), shot(RIVAL, 690, True, "fg3"), shot(RIVAL, 720, True, "fg3")]
    [alert] = review(at(T + 10, log, own_timeouts=[T]))
    assert "tirador" in " ".join(p["message"] for p in alert.proposal).lower()


def test_a_rival_timeout_proposes_to_receive_the_restart_and_to_keep_the_intensity():
    [alert] = review(at(T + 10, OWN_RUN, rival_timeouts=[T]))
    texts = " ".join(p["message"] for p in alert.proposal).lower()
    assert "saque" in texts and "intensidad" in texts


# --- once per timeout and not for old ones -----------------------------------------------------------------------------

def test_each_timeout_is_reviewed_once():
    e = engine()
    assert review(at(T + 10, RIVAL_RUN, own_timeouts=[T]), e)
    assert not review(at(T + 20, RIVAL_RUN, own_timeouts=[T]), e)
    assert review(at(T + 100, RIVAL_RUN, own_timeouts=[T, T + 90]), e)          # the new one


def test_the_timeouts_of_long_ago_are_not_reviewed_when_the_engine_starts_late():
    assert not review(at(T + 900, RIVAL_RUN, own_timeouts=[T], period=3, remaining=300))


@pytest.mark.parametrize("home", [OWN, RIVAL])
@pytest.mark.parametrize("scorer, points, said", [
    (OWN, 3, "para cortar nuestro parcial ({})"), (RIVAL, 3, "para cortar el parcial rival ({})"),                          # the run is the reason...
    (OWN, 1, "sin anotar el rival. Ha ido bien: parcial {} a favor"), (RIVAL, 1, "sin anotar. Ha ido mal: parcial {} en contra")])   # ...or the balance next to another one
def test_a_review_writes_the_run_in_the_order_of_the_scoreboard_regression(home, scorer, points, said):
    """Bug (#1445): with the rival as the local team the same message said «para cortar nuestro parcial (0-9)» and «parcial 9-0 a favor» (the local team goes first, #560)."""
    match = Match()
    for at in (100, 130, 150, 160):
        match.score(scorer, points, at=at)
    match.timeout(RIVAL if scorer == OWN else OWN, at=180)
    [alert] = review(LiveEngine().update(match.document(home=home)))
    assert said.format(f"{4 * points}-0" if scorer == home else f"0-{4 * points}") in alert.message


def test_a_review_said_late_tells_the_score_of_the_timeout_regression():
    """Bug (#1453): next to the clock of the timeout it said the score of the moment of the alert (an app opened with the game started, a scoresheet that comes late)."""
    match = Match().score(OWN, 2, at=100).score(RIVAL, 3, at=130).timeout(OWN, at=140).score(RIVAL, 2, at=200).score(OWN, 3, at=230)
    [alert] = review(match.snapshot())
    assert "(1.er cuarto, 7:40, 2-3)" in alert.message


# --- the two minutes after ---------------------------------------------------------------------------------------------

def test_an_own_timeout_that_worked_says_so_and_asks_to_keep_what_was_done():
    log = [*RIVAL_RUN, pts(OWN, T + 40, 3), pts(OWN, T + 70), pts(OWN, T + 100, 2), pts(OWN, T + 110)]       # 9-0 against, then +9 after the timeout
    [alert] = followup(at(T + 125, log, own_timeouts=[T]))
    assert alert.severity == "info" and alert.evidence["worked"] is True and alert.evidence["net"] == 9
    assert "Tras el tiempo muerto propio" in alert.message and "funcionado" in alert.message
    assert any("mantener" in p["message"].lower() for p in alert.proposal)


def test_an_own_timeout_that_did_not_work_proposes_another_one_or_a_change():
    log = [*RIVAL_RUN, pts(RIVAL, T + 40, 3), pts(RIVAL, T + 70), pts(OWN, T + 100, 2), pts(RIVAL, T + 110, 3)]
    [alert] = followup(at(T + 125, log, own_timeouts=[T]))
    assert alert.evidence["worked"] is False and "no ha funcionado" in alert.message.lower()
    kinds = [p["type"] for p in alert.proposal]
    assert "timeout" in kinds and "tactic" in kinds


def test_it_waits_for_the_two_minutes_and_is_said_once():
    e = engine()
    log = [*RIVAL_RUN, pts(OWN, T + 40, 3)]
    assert not followup(at(T + 80, log, own_timeouts=[T]), e)
    assert followup(at(T + 125, log, own_timeouts=[T]), e)
    assert not followup(at(T + 140, log, own_timeouts=[T]), e)


def test_a_rival_timeout_is_followed_up_only_when_the_rival_answers_strongly():
    answered = [*OWN_RUN, pts(RIVAL, T + 40, 3), pts(RIVAL, T + 60, 2), pts(RIVAL, T + 90, 3), pts(RIVAL, T + 110, 2)]
    [alert] = followup(at(T + 125, answered, rival_timeouts=[T]))
    assert "Tras el tiempo muerto del rival" in alert.message and alert.evidence["worked"] is True
    quiet = [*OWN_RUN, pts(RIVAL, T + 40, 2), pts(OWN, T + 70, 2)]
    assert not followup(at(T + 125, quiet, rival_timeouts=[T]))


def test_what_happens_in_the_next_period_does_not_count_for_the_timeout_of_the_last_minute():
    log = [pts(OWN, 1170, 2), pts(RIVAL, 1210, 3), pts(RIVAL, 1230, 3)]
    s = at(1300, log, own_timeouts=[1160], period=3, remaining=500)
    [alert] = followup(s)
    assert alert.evidence["net"] == 2 and alert.evidence["window_s"] == 40            # only what was left of the period


# #931 (feedback 2536159, 3rd quarter): an own timeout was «sin motivo claro» after a 6-0 against. The run alert looks at 150 s (``run_window_s``) and the review
# looked at 120 s, so a run that began 140 s before the timeout was a run for one and nothing for the other.
def test_a_run_of_the_alert_window_is_the_reason_of_the_timeout_regression():
    m = Match().lineup(OWN, ["p1"], at=1200).lineup(RIVAL, ["r1"], at=1200)
    for t in (1360, 1380, 1400):
        m.score(RIVAL, 2, at=t, player="r1")
    m.timeout(OWN, at=1500)
    [alert] = [a for a in m.evaluate() if a.id == "timeout_review"]
    assert alert.evidence["reason"] == "run" and "6" in alert.message


def test_a_run_older_than_the_window_is_still_no_reason():
    m = Match().lineup(OWN, ["p1"], at=1200).lineup(RIVAL, ["r1"], at=1200)
    for t in (1300, 1310, 1320):
        m.score(RIVAL, 2, at=t, player="r1")
    m.timeout(OWN, at=1500)
    [alert] = [a for a in m.evaluate() if a.id == "timeout_review"]
    assert alert.evidence["reason"] != "run"


@pytest.mark.parametrize("called_by", ["own", "rival"])
@pytest.mark.parametrize("against", [0, 1, 2, 3, 4, 5])
def test_the_reason_and_the_run_of_the_text_agree_regression(called_by, against):
    """León - Extremadura 2524511 (feedback 0.8.0, #1213): the rival stopped the game after a 7-2 against it and the review said «sin motivo claro» next to «parcial 7-2 a favor»:
    the reason needed 6 net points and the good/bad balance 4. A run the text calls a run (4 points or more) is the reason, and is said once (#1450)."""
    caller, other = (OWN, RIVAL) if called_by == "own" else (RIVAL, OWN)
    match = Match().lineup(OWN, ["a", "b", "c", "d", "e"], at=640).lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"], at=640)      # fresh from the bench: tiredness is not the reason
    match.score(other, 2, 660).miss(other, 675).score(other, 3, 690).miss(other, 705).score(other, 2, 720)      # 7 points in 5 shots: a run, not «scores everything»
    for i in range(against):
        match.score(caller, 1, 740 + i)
    [alert] = [a for a in match.timeout(caller, T).evaluate() if a.id == "timeout_review"]
    run = 7 - against >= 4
    assert (alert.evidence["reason"] == "run", alert.message.count("parcial"), "sin motivo claro" in alert.message) == (run, int(run), not run)


@pytest.mark.parametrize("called_by, said", [("own", "para cortar el parcial rival (0-7)"), ("rival", "para cortar nuestro parcial (7-0)")])
@pytest.mark.parametrize("before", [(), (2,), (2, 2), (3, 3, 2)])
def test_a_timeout_after_an_unanswered_run_is_to_stop_it_whatever_came_before_regression(called_by, said, before):
    """#1450: the run alert counts from the last point of the team and the review counted the whole 2:30, so a 0-7 in 1:10 was «sin motivo claro» if we had scored 4 points just before it."""
    caller, other = (OWN, RIVAL) if called_by == "own" else (RIVAL, OWN)
    match = Match().lineup(OWN, ["a", "b", "c", "d", "e"], at=620).lineup(RIVAL, ["r1", "r2", "r3", "r4", "r5"], at=620)
    for i, points in enumerate(before):
        match.score(caller, points, 650 + 10 * i)
    [alert] = [a for a in match.score(other, 3, 690).score(other, 2, 710).score(other, 2, 730).timeout(caller, T).evaluate() if a.id == "timeout_review"]
    assert alert.evidence["reason"] == "run" and said in alert.message
    assert alert.message.count("parcial") == 1, "the balance of the 2:30 (2-7) next to the run (0-7) reads like another run"
