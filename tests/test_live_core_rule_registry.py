"""Rule registry and the per-rule switch (issue #236).

Every rule has an id; ``RuleConfig.rules_off`` (a package ``rule_config`` entry) turns rules off without a new app
build and lets the evaluator compare configurations. Nothing is off by default and the stock behaviour must not change.
"""
import json

import pytest

from src.live_core.advice import RULES, AdviceEngine
from src.live_core.config import RULE_IDS, RuleConfig, unknown_rule_ids
from tests.builders import BASE, OWN, RIVAL, _player, _stats, ff_snap, snap
from tests.test_live_core_rival_alerts import BASELINES as RIVAL_BASELINES, rival_snap
from tests.test_live_core_players import basket as pl_basket, impact as pl_impact, pl_snap, player as pl_player
from tests.test_live_core_key_bench import BASE as KB_BASE, finish as kb_finish
from tests.test_live_core_closing import end_of as cl_end_of, finish as cl_finish, pace_late as cl_pace_late, pts as cl_pts
from tests.test_live_core_plusminus import stage as pm_stage
from tests.test_live_core_zone_rules import cell as zr_cell, player as zr_player, zone_snap as zr_snap
from tests.test_live_core_j8_g4 import orb_snap as j8_snap, team_snap as g4_snap
from tests.test_live_core_p6_c2 import comeback_snap as p6_comeback_snap
from tests.test_live_core_sanctions import player as sa_player, snapshot as sa_evaluate_snap
from tests.test_live_core_streaks import free_throws, shots
from tests.test_live_core_rest import TABLE as REST_TABLE, decided as rest_decided
from tests.test_live_core_rival_zones import zsnap
from tests.test_live_core_timeout_review import RIVAL_RUN as tr_run, T as tr_t, at as tr_at
from tests.test_live_core_win_flip import board as wf_board

EXPECTED_IDS = ("foul_trouble", "rival_foul_trouble", "formation_lineup", "team_fouls", "rival_run", "turnover_streak",
                "fatigue_high", "four_factors_lever", "rival_hot_player", "rival_zone", "rest_starters", "own_key_bench",
                "cold_shooting", "rival_hot_shooting", "free_throw_cold",
                "scoring_drought", "long_run", "game_flow_windows",
                "rival_player_form", "own_player_form", "rival_star_bench",
                "disqualification", "timeout_budget", "first_half_timeouts", "key_fouls_close", "rival_foul_pair",
                "closing_briefing", "period_summary", "advantage_management", "pace_control",
                "lineup_net", "player_plus_minus", "own_zones", "rival_defence_zones", "rival_zone_player", "paint_battle",
                "after_timeout_scoring", "timeout_review", "timeout_followup", "own_orb_player", "static_offense",
                "period_edges", "comeback_plan", "win_flip")


def _engine(rules_off=(), **kw):
    return AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL, config=RuleConfig(rules_off=tuple(rules_off)), **kw)


def _fouls():
    players = {"p1": _player("Ana", OWN, pf=3), "r1": _player("Rival Uno", RIVAL, pf=3)}
    # both teams scored a minute ago: a game with no scoring at all would (rightly) raise the drought alerts
    log = [[500, team, kind, value, "p1"] for team in (OWN, RIVAL) for kind, value in (("fg2", 1), ("pts", 2))]
    return in_play(snap(period=3, players=players, log=log))


def _bonus():
    return snap(period=2, fouls_by_period={OWN: {"2": 4}, RIVAL: {"2": 4}})


def in_play(snapshot):
    """The default test snapshot has the clock at 0:00 (the end of a period, when the period summary is said): mid-period here."""
    snapshot["remaining"] = 300
    return snapshot


def _run():
    return in_play(snap(elapsed=1110, log=[[880, OWN, "fg2", 1, "p1"], [880, OWN, "pts", 2, "p1"],   # our last basket, before the run window
                               [1000, RIVAL, "pts", 3], [1040, RIVAL, "pts", 2], [1100, RIVAL, "pts", 3]]))


def _turnovers():
    return snap(elapsed=1100, log=[[1000 + 10 * i, OWN, "tov", 1] for i in range(5)])


def _fatigue():
    return snap(elapsed=1200, players={"p1": _player("Ana", OWN, stint=720, minutes=1100)})


def _zone():
    s = zsnap({"left_corner_three": {"a": 8, "m": 6, "pts": 18}})
    return s


def _formation():
    players = {f"f{i}": _player(f"Jug {i}", OWN) for i in range(1, 6)}
    return snap(period=3, players=players)


FORMATION_ROSTER = {f"f{i}": {"team_id": OWN, "formacion": False} for i in range(1, 6)}

# rule id -> (builder of a snapshot where it fires, advice ids it emits, extra engine kwargs)
SCENARIOS = {
    "foul_trouble": (_fouls, {"foul_trouble"}, {}),
    "rival_foul_trouble": (_fouls, {"rival_foul_trouble"}, {}),
    "formation_lineup": (_formation, {"formation_lineup"}, {"roster": FORMATION_ROSTER}),
    "team_fouls": (_bonus, {"team_fouls_bonus", "rival_near_bonus"}, {}),
    "rival_run": (_run, {"rival_run"}, {}),
    "turnover_streak": (_turnovers, {"turnover_streak"}, {}),
    "fatigue_high": (_fatigue, {"fatigue_high"}, {"baselines": BASE}),
    "four_factors_lever": (lambda: ff_snap(_stats(tov=22), _stats()), {"four_factors_lever"}, {}),
    "rival_hot_player": (lambda: rival_snap({"orb": 4}), {"rival_hot_player"}, {"rival_baselines": RIVAL_BASELINES}),
    "rival_zone": (_zone, {"rival_zone"}, {}),
    "rest_starters": (rest_decided, {"rest_starters"}, {"baselines": REST_TABLE}),
    "own_key_bench": (lambda: kb_finish().snapshot(), {"own_key_bench"}, {"baselines": KB_BASE}),
    "cold_shooting": (lambda: snap(elapsed=400, log=shots(OWN, [0] * 8)), {"cold_fg_streak"}, {}),
    "rival_hot_shooting": (lambda: snap(elapsed=400, log=shots(RIVAL, [1] * 8) + shots(RIVAL, [1] * 6, points=3, start=300)),
                           {"rival_hot_streak", "rival_3p_streak"}, {}),
    "free_throw_cold": (lambda: snap(elapsed=400, log=free_throws(OWN, [0] * 8)), {"ft_cold"}, {}),
    "scoring_drought": (lambda: snap(elapsed=400, log=[[100, OWN, "pts", 2, "p1"]]), {"own_drought", "fg_drought", "rival_drought"}, {}),
    "long_run": (lambda: snap(elapsed=330, log=[[t, RIVAL, "pts", 2, "p1"] for t in (100, 140, 180, 220, 260, 300)]), {"long_run"}, {}),
    "rival_player_form": (lambda: pl_snap({"r1": pl_player("Rita", RIVAL)}, [pl_basket(RIVAL, "r1", 250, 3), pl_basket(RIVAL, "r1", 310, 2),
                                                                         pl_basket(RIVAL, "r1", 380, 2)]), {"rival_hot_run"}, {}),
    "own_player_form": (lambda: pl_snap({"p1": pl_player("Ana", OWN)}, [pl_basket(OWN, "p1", 250, 3), pl_basket(OWN, "p1", 310, 2),
                                                                      pl_basket(OWN, "p1", 380, 2)]), {"own_hot_player"}, {}),
    "rival_star_bench": (lambda: [snap(elapsed=300, players={"r1": pl_player("Rita", RIVAL)}),
                                  snap(elapsed=330, players={"r1": pl_player("Rita", RIVAL, on_court=False)})],
                         {"rival_star_out"}, {"rival_baselines": {"r1": {"name": "Rita", "avg_min": 1500, "impact40": pl_impact(24.0)}}}),
    "disqualification": (lambda: snap(elapsed=400, players={"p1": sa_player("Ana", OWN, unsportsmanlike=1)}), {"disqualification_risk"}, {}),
    "timeout_budget": (lambda: sa_evaluate_snap(period=4, elapsed=2200, remaining=200), {"timeout_budget"}, {}),
    "first_half_timeouts": (lambda: sa_evaluate_snap(period=2, elapsed=1100, remaining=100), {"first_half_timeouts"}, {}),
    "key_fouls_close": (lambda: sa_evaluate_snap(period=4, elapsed=2300, remaining=100, score={OWN: 60, RIVAL: 58},
                                                 players={"g1": sa_player("Guard Uno", OWN, pf=4)}), {"key_fouls_close"}, {"baselines": REST_TABLE}),
    "rival_foul_pair": (lambda: snap(elapsed=400, players={"r1": sa_player("Rita", RIVAL, pf=3), "r2": sa_player("Rosa", RIVAL, pf=4)}),
                        {"rival_foul_pair"}, {}),
    "closing_briefing": (lambda: cl_finish(), {"closing_briefing"}, {}),
    "period_summary": (lambda: cl_end_of(1, [cl_pts(OWN, 100)]), {"period_summary"}, {}),
    "advantage_management": (lambda: cl_finish(remaining=280, margin=10), {"advantage_management"}, {}),
    "pace_control": (lambda: cl_pace_late(), {"pace_control"}, {}),
    "lineup_net": (lambda: pm_stage(), {"lineup_net"}, {}),
    "player_plus_minus": (lambda: pm_stage(net=0, seconds=60, stint_pm={"g1": -9}, stint=300), {"player_plus_minus"}, {}),
    "own_zones": (lambda: zr_snap(own={"restricted_area": zr_cell(7, 7, 14)}), {"own_zone_hot"}, {}),
    "rival_defence_zones": (lambda: zr_snap(own={"restricted_area": zr_cell(3, 3, 6)}), {"rival_concedes_zone"},
                            {"zone_ref": {"league": {"restricted_area": zr_cell(100, 65, 130)}, "rival_conceded": {"restricted_area": zr_cell(60, 48, 96)}}}),
    "rival_zone_player": (lambda: zr_snap(players={"r1": zr_player("Rita", RIVAL)},
                                          zone_players={OWN: {}, RIVAL: {"r1": {"right_wing_three": zr_cell(4, 3, 9)}}}), {"rival_player_zone"}, {}),
    "paint_battle": (lambda: zr_snap(rival={"restricted_area": zr_cell(9, 7, 22)}), {"paint_battle"}, {}),
    "after_timeout_scoring": (lambda: in_play(snap(elapsed=1500, period=3, log=[[100, RIVAL, "timeout", 1, None], [112, RIVAL, "pts", 2, "p1"], [400, RIVAL, "timeout", 1, None], [420, RIVAL, "pts", 2, "p1"]])),
                              {"rival_scores_after_timeout"}, {}),
    "timeout_review": (lambda: tr_at(tr_t + 10, tr_run, own_timeouts=[tr_t]), {"timeout_review"}, {}),
    "timeout_followup": (lambda: tr_at(tr_t + 125, tr_run, own_timeouts=[tr_t]), {"timeout_followup"}, {}),
    "own_orb_player": (lambda: j8_snap(4), {"own_orb_player"}, {}),
    "static_offense": (lambda: g4_snap(14, 4), {"static_offense"}, {}),
    "period_edges": (lambda: cl_end_of(2, [cl_pts(RIVAL, 50, 3), cl_pts(RIVAL, 100, 2), cl_pts(RIVAL, 650, 2), cl_pts(RIVAL, 700, 2)]),
                     {"period_edge_deficit"}, {}),
    "comeback_plan": (lambda: p6_comeback_snap(-9), {"comeback_plan"}, {}),
    "win_flip": (lambda: [wf_board(6, 1200), wf_board(-8, 1380)], {"win_flip"}, {}),
    "game_flow_windows": (lambda: snap(elapsed=350, log=[[t, RIVAL, "orb", 1, "p1"] for t in (250, 300, 340)]), {"rival_orb_window"}, {}),
}


def _ids(engine, snapshot):
    """Ids emitted by evaluating the snapshot twice (an alert that asks for confirmation needs two evaluations). A list of
    snapshots is evaluated in order (a rule that remembers the previous evaluation needs a change to say something)."""
    snapshots = snapshot if isinstance(snapshot, list) else [snapshot]
    return {a.id for _ in range(2) for s in snapshots for a in engine.evaluate(s)}


def test_every_rule_has_a_unique_id_and_the_registry_matches_the_known_ids():
    assert tuple(rule_id for rule_id, _ in RULES) == EXPECTED_IDS
    assert RULE_IDS == EXPECTED_IDS


def test_nothing_is_off_by_default():
    assert RuleConfig().rules_off == ()
    for rule_id, (build, emits, kw) in SCENARIOS.items():
        assert emits <= _ids(_engine(**kw), build()), f"{rule_id} should fire in its scenario"


@pytest.mark.parametrize("rule_id", EXPECTED_IDS)
def test_turning_a_rule_off_silences_only_its_alerts(rule_id):
    build, emits, kw = SCENARIOS[rule_id]
    before = _ids(_engine(**kw), build())
    after = _ids(_engine([rule_id], **kw), build())
    assert emits <= before
    assert not (emits & after)
    assert after == before - emits, "no other rule may change"


def test_own_and_rival_foul_alerts_switch_independently():
    off_own = _ids(_engine(["foul_trouble"]), _fouls())
    assert "foul_trouble" not in off_own and "rival_foul_trouble" in off_own
    off_rival = _ids(_engine(["rival_foul_trouble"]), _fouls())
    assert "foul_trouble" in off_rival and "rival_foul_trouble" not in off_rival


def test_the_output_order_does_not_change_with_the_registry_split():
    """Own fouls (warning) and rival fouls (info) used to come from one rule: the sorted output must be the same."""
    out = AdviceEngine(own_team_id=OWN, rival_team_id=RIVAL).evaluate(_fouls())
    assert [(a.id, a.severity) for a in out] == [("foul_trouble", "warning"), ("rival_foul_trouble", "info")]


def test_a_package_rule_config_switches_rules_off_from_json():
    config = RuleConfig.from_dict(json.loads('{"rules_off": ["rival_run", "turnover_streak"], "run_points": 6}'))
    assert config.rules_off == ("rival_run", "turnover_streak") and config.run_points == 6
    assert not config.enabled("rival_run") and config.enabled("fatigue_high")
    hash(config)  # frozen dataclass: the list of the JSON became a tuple


def test_unknown_ids_are_ignored_by_the_engine_but_reported_for_validation():
    """A package written for a newer engine may name a rule this one does not know: it must not crash the app."""
    config = RuleConfig.from_dict({"rules_off": ["rival_run", "does_not_exist"]})
    assert _ids(_engine(config.rules_off), _run()) == set()
    assert unknown_rule_ids(config.rules_off) == ("does_not_exist",)
    assert unknown_rule_ids(["rival_run"]) == ()


def test_a_non_list_rules_off_is_ignored_instead_of_breaking_the_package():
    assert RuleConfig.from_dict({"rules_off": "rival_run"}).rules_off == ()
    assert RuleConfig.from_dict({"rules_off": None}).rules_off == ()


def test_the_rules_off_switch_travels_in_the_package_and_reaches_the_engine():
    from src.live_core.package import PreparationPackage

    package = PreparationPackage(
        collection="c", season="s", team={"id": OWN, "name": "A"}, rival={"id": RIVAL, "name": "B"},
        tables={"players": {}}, created_at="2026-10-14T00:00:00Z", rule_config={"rules_off": ["rival_run"]},
    )
    engine = AdviceEngine.from_package(PreparationPackage.loads(package.dumps()))
    assert "rival_run" not in _ids(engine, _run())
    assert "turnover_streak" in _ids(AdviceEngine.from_package(package), _turnovers())
