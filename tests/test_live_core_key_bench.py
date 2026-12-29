"""A key own player on the bench in a close finish (issue #1449).

The engine told when the RIVAL's star left the court and not when ours was not on it. In 6,419 cases of the archive (the two players with most minutes of each team, 6 points or less with 5:00 to
play) 18 % spent two minutes or more seated without being out. Agreed with the user on 29/12/2026: 6 points or less, 5:00 or less left, the two key players, a minute seated or more, and with four
fouls only information. Who is key is not who plays most: it is the weight of ``live_core.key_players`` (the user found the minutes too weak).
"""
import gzip
import json
from pathlib import Path

import pytest

from live_helpers import TABLE
from src.live_core.config import RuleConfig
from src.live_core.engine import LiveEngine
from src.live_core.fbcyl_adapter import to_feb_document
from tests.builders import OWN, RIVAL, Match
from tests.test_live_core_key_players import SEASON

BASE = {pid: {**TABLE.get(pid, {}), **row} for pid, row in SEASON.items()}          # by weight: g1, w1, b1...; by minutes: d1, g1, b1...
FIVE = ("g1", "w1", "w2", "b1", "g3")
RIVALS = ("r1", "r2", "r3", "r4", "r5")


def finish(margin=2, out_at=2160, now=2220, who="g1", into="g2", fouls=0, five=FIVE, sanction=None, stays=False):
    """A game with ``margin`` for us in which the five have scored alike, ``who`` has ``fouls`` and sits down at ``out_at`` (game second) unless she ``stays``, and the last play is at ``now``."""
    match = Match().lineup(OWN, five).lineup(RIVAL, RIVALS)
    for i, pid in enumerate(2 * five):
        match.score(OWN, 2, at=60 + 20 * i, player=pid).score(RIVAL, 2, at=70 + 20 * i, player="r1")
    for i in range(fouls):
        match.foul(OWN, who, at=300 + 300 * i, drawn_by="r1")
    if sanction:
        match.foul(OWN, who, at=1700, kind=sanction)
    ahead, points = (OWN if margin > 0 else RIVAL), abs(margin)
    while points:
        value = 2 if points in (2, 4) else 3
        match.score(ahead, value, at=1730, player=five[-1] if ahead == OWN else "r1")
        points -= value
    if who and not stays:
        match.substitution(OWN, who, into, at=out_at)
    return play(match, now)


def play(match, now):
    return match.miss(RIVAL, at=now - 1).rebound(OWN, at=now, player="w2")


def key_bench(match, engine=None, **config):
    engine = engine or match.engine(baselines=BASE, config=RuleConfig(gender="F", **config))
    return [a for a in engine.evaluate(match.snapshot()) if a.id == "own_key_bench"]


def test_a_key_player_who_has_been_a_minute_on_the_bench_of_a_close_finish_is_a_warning():
    [alert] = key_bench(finish())
    assert alert.message == "Final igualado (+2 a 3:00): g1, jugadora clave, lleva 1:00 en el banquillo."
    assert (alert.severity, alert.category) == ("warning", "descanso")
    assert alert.evidence == {"player_id": "g1", "team_id": OWN, "pf": 0, "bench_s": 60, "margin": 2, "remaining_s": 180}


def test_the_proposal_brings_her_in_for_the_closest_role():
    [alert] = key_bench(finish())
    [swap] = alert.proposal
    assert (swap["type"], swap["in_id"], swap["out_id"]) == ("sub", "g1", "g3") and swap["message"].startswith("Entra g1 por g3")


def test_it_never_takes_out_the_other_key_player_and_with_nobody_like_her_it_says_it_in_words():
    same_role = {**BASE, "w1": {**BASE["w1"], "z": BASE["g1"]["z"]}}                               # the closest role on court is the other key player's
    match = finish()
    [alert] = key_bench(match, match.engine(baselines=same_role, config=RuleConfig()))
    assert alert.proposal[0]["out_id"] == "g3"
    [alert] = key_bench(match, rec_max_role_distance=0.01)
    assert [(p["type"], p["message"], p["player_id"]) for p in alert.proposal] == [("tactic", "Valorar que vuelva a pista", "g1")]


@pytest.mark.parametrize("case", [
    dict(out_at=2161),                                      # 59 s
    dict(margin=7), dict(margin=-7),
    dict(out_at=2020, now=2099),                            # 5:01 left
    dict(who="b1", into="b2"),                              # the third
    dict(who="d1", into="w2", five=("g1", "w1", "d1", "b1", "g3")),        # who plays most and neither scores nor adds
    dict(who=None),                                         # everybody on court
    dict(fouls=5),                                          # she is out
    dict(sanction="disqualifying"),
], ids=["menos de un minuto", "7 arriba", "7 abajo", "aún pronto", "no es clave", "la que más juega", "en pista", "eliminada", "descalificada"])
def test_otherwise_nothing_is_said(case):
    assert key_bench(finish(**case)) == []


def test_nor_when_the_game_is_over():
    assert key_bench(finish(now=2380).period_end(4)) == []


@pytest.mark.parametrize("case", [dict(margin=6), dict(margin=-6), dict(margin=0), dict(out_at=1800, now=2100), dict(who="w1", into="w2", five=("g1", "w1", "g3", "b1", "b3"))],
                         ids=["6 arriba", "6 abajo", "empate", "a falta de 5:00", "la otra clave"])
def test_the_edges_are_inside(case):
    assert len(key_bench(finish(**case))) == 1


def test_with_four_fouls_it_is_only_information():
    """The coach is saving her: it says it, and that the moment of her return is a decision."""
    [alert] = key_bench(finish(fouls=4))
    assert alert.severity == "info" and alert.message.endswith("lleva 1:00 en el banquillo con 4 faltas.")
    assert [p["type"] for p in alert.proposal] == ["tactic"] and "una falta" in alert.proposal[0]["message"]


def test_with_three_fouls_she_can_come_back_and_the_proposal_says_it():
    [alert] = key_bench(finish(fouls=3))
    assert alert.severity == "warning" and alert.proposal[0]["in_id"] == "g1" and "Entra con 3 faltas" in alert.proposal[0]["message"]


def test_when_one_of_them_does_not_play_today_the_next_one_is_key():
    [alert] = key_bench(finish(who="b1", into="b2", five=("g2", "w1", "w2", "b1", "g3")))       # g1 is not here
    assert alert.evidence["player_id"] == "b1"


def test_it_is_said_once_and_again_in_the_overtime():
    match = finish(margin=0)
    engine = match.engine(baselines=BASE, config=RuleConfig())
    said = [len(key_bench(match, engine)), len(key_bench(play(match, 2280), engine))]
    match.substitution(OWN, "g2", "g1", at=2290).substitution(OWN, "g1", "g2", at=2300)          # back and out again
    said += [len(key_bench(play(match, 2380), engine)), len(key_bench(play(match, 2420), engine))]
    assert said == [1, 0, 0, 1]


def test_it_is_not_said_of_whoever_the_engine_has_just_asked_to_rest():
    """Played with the real rules: g1 has not sat down in 35 minutes, the engine says it and the coach takes her off."""
    match = finish(who=None, now=2100)
    engine = match.engine(baselines=BASE, config=RuleConfig())
    tired = {a.evidence["player_id"] for a in engine.evaluate(match.snapshot()) if a.id == "fatigue_high"}
    match.substitution(OWN, "g1", "g2", at=2150)
    assert "g1" in tired and key_bench(play(match, 2215), engine) == []
    assert len(key_bench(play(match, 2100 + RuleConfig().conflict_window_s - 1), engine)) == 0


def test_it_waits_while_the_substitutions_of_a_stoppage_are_being_written():
    """FEB writes them with the clock of the stoppage, some seconds later: she may be coming in."""
    match = finish()
    match.foul(RIVAL, "r1", at=2225, drawn_by="g3")
    assert key_bench(match) == []


def test_without_the_season_nobody_is_key():
    match = finish()
    assert key_bench(match, match.engine()) == []


def test_in_a_basic_scoresheet_the_valuation_does_not_decide_who_is_key():
    """FBCYL without rebounds or assists: the package says it (its rates) and the points and the minutes choose."""
    match = finish(who="b1", into="b2")
    season = {pid: {**row, "rates": {"orb40": 0.0, "drb40": 0.0}} for pid, row in {**BASE, "b1": {**BASE["b1"], "val_per40": 60.0}}.items()}
    full = {**season, "g1": {**season["g1"], "rates": {"orb40": 1.0, "drb40": 3.0}}}
    said = [key_bench(match, match.engine(baselines=table, config=RuleConfig())) for table in (full, season)]
    assert [len(alerts) for alerts in said] == [1, 0]


# -- since when a player is on the bench ------------------------------------------------------------------------------------------------


def test_the_snapshot_says_since_when_whoever_has_played_is_on_the_bench():
    match = finish()
    players = match.snapshot()["players"]
    assert players["g1"]["left_at"] == 2160 and "left_at" not in players["g2"]                   # g2 is on court
    assert "left_at" not in match.substitution(OWN, "g2", "g1", at=2230).snapshot()["players"]["g1"]


def test_so_it_does_in_a_real_fbcyl_match():
    raw = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / "fbcyl_game_ok.json.gz").read_bytes()))
    snap = LiveEngine().update(to_feb_document(raw))
    bench = [p for p in snap["players"].values() if not p["on_court"] and p["minutes"] > 0]
    assert len(bench) > 5 and all(0 < p["left_at"] <= snap["elapsed"] for p in bench)
