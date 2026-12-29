"""Rule thresholds. Business logic for the coaching staff: proposed defaults, meant to be
confirmed and, later, edited by the user (they travel inside the preparation package)."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict, Iterable, Optional, Tuple

from .clutch import CLOSE_MARGIN

# Ids of the alert rules, in evaluation order (advice.RULES). A package can switch any of them off with
# ``rule_config["rules_off"]``. ``team_fouls`` covers both team_fouls_bonus and rival_near_bonus.
RULE_IDS: Tuple[str, ...] = (
    "foul_trouble", "rival_foul_trouble", "formation_lineup", "team_fouls", "rival_run", "turnover_streak",
    "fatigue_high", "four_factors_lever", "rival_hot_player", "rival_zone", "rest_starters", "own_key_bench",
    "cold_shooting", "rival_hot_shooting", "free_throw_cold", "scoring_drought", "long_run", "game_flow_windows",
    "rival_player_form", "own_player_form", "rival_star_bench",
    "disqualification", "timeout_budget", "first_half_timeouts", "key_fouls_close", "rival_foul_pair",
    "closing_briefing", "period_summary", "advantage_management", "pace_control",
    "lineup_net", "player_plus_minus", "own_zones", "rival_defence_zones", "rival_zone_player", "paint_battle",
    "after_timeout_scoring", "timeout_review", "timeout_followup", "own_orb_player", "static_offense",
    "period_edges", "comeback_plan", "win_flip",
)
# Engine features that can be switched off with ``rules_off`` like a rule but have no alerts of their own.
FEATURE_IDS: Tuple[str, ...] = ("game_context",)


def unknown_rule_ids(rule_ids: Iterable[str]) -> Tuple[str, ...]:
    """Ids that are neither rules nor switchable features of this engine. The engine ignores them (a package written
    for a newer engine must not crash the app); tools that write a package or a configuration use this to reject typos."""
    return tuple(r for r in rule_ids if r not in RULE_IDS and r not in FEATURE_IDS)


# The win probability calibrated per family of competitions (issue #567, study of 26/10/2026 on 2,886 games): the package says the gender of its
# competition and gets these values unless it overrides them; men's margins spread more and their home court is worth more, and in both families the
# prior of the matchup (now a Bayesian rating of the teams) weighs more than the factors of the game.
WP_BY_GENDER: Dict[str, Dict[str, float]] = {
    "F": {"wp_sigma": 14.0, "wp_home_adv": 5.0, "wp_n0": 960.0},     # LF Endesa, LF Challenge, L.F.-2: log loss 0.3926 -> 0.3905 (cross-fitted)
    "M": {"wp_sigma": 15.0, "wp_home_adv": 7.0, "wp_n0": 960.0},     # Primera and Segunda FEB: 0.4403 -> 0.4276; wp_n0 1920 fits 0.0001 better, 960 is the smaller step
}


@dataclass(frozen=True)
class RuleConfig:
    # Rules and features switched off (ids in RULE_IDS and FEATURE_IDS). Nothing is off by default.
    rules_off: Tuple[str, ...] = ()
    # Gender of the competition ("F"/"M"): the words of the alerts agree with it; in doubt, the neutral masculine (issue #475, lexicon.py).
    gender: str = ""
    # Game context: a game is "decided" with this margin and less time left of the 4th period, and "close_late" within
    # this margin and this much time left of the 4th period (or in overtime). Alerts change one level (game_context).
    # Illegal lineup: players of "formación" that must be on court at all times (0 = the competition has no such rule), and
    # how many consecutive evaluations the violation must last before it is said (a substitution is two feed lines).
    formation_min_on_court: int = 2
    # Box score tab (#593): the advanced figures and the comparison with the player's own average wait for this much game of his (seconds), and a column
    # is at its strongest colour at this many noises away from what he usually does in his minutes (provisional, to be tuned with real matches).
    boxscore_min_seconds: int = 120
    boxscore_z_max: float = 2.0
    formation_confirm_polls: int = 2
    decided_margin: int = 20
    # In a decided game (#320) only fatigue and rotation alerts are shown (False: everything as in any other phase), and fatigue
    # alerts this many index points earlier: nobody should be left tired when nothing is at stake.
    decided_only_rotation: bool = True
    decided_fatigue_offset: float = 15.0
    # Rest in a decided game: a player is important with at least this average and this many seconds played today.
    rest_important_avg_min_s: int = 1200
    rest_important_today_s: int = 600
    # Our key players: the ones with most weight in the team today (``key_players``; agreed with the user on 29/12/2026, #1449, #1456). One of them on the bench in a close finish: seated for
    # ``key_bench_s`` or more, with ``key_bench_left_s`` or less of the game to play and the margin of a close game (``close_margin``).
    own_key_n: int = 2
    key_bench_s: int = 60
    key_bench_left_s: int = 300
    decided_remaining_s: int = 480
    close_margin: int = CLOSE_MARGIN          # the close game of the clutch window too (``clutch.CLOSE_MARGIN``)
    close_remaining_s: int = 120   # 2:00 since #932 (feedback 2536159); it was 4:00
    # Shooting streaks (last N attempts, oldest first): own cold field goals / threes (made at most), rival hot field goals /
    # threes (made at least), own free throws at or below this share with at least this many attempts (issue #243).
    cold_fg_n: int = 8
    cold_fg_max_made: int = 0
    cold_3p_n: int = 7
    cold_3p_max_made: int = 0
    hot_fg_n: int = 8
    hot_fg_min_made: int = 7
    hot_3p_n: int = 6
    hot_3p_min_made: int = 5
    ft_cold_min_attempts: int = 8
    ft_cold_max_pct: float = 0.5
    # Game flow (issue #242): own drought (warning; critical from the second value), rival drought (a window to run), no field
    # goal; long run against (net points in the window), run for us (net, in run_window_s); counts in the flow window: rival
    # offensive rebounds, rival points within a few seconds of our turnovers, rival turnovers. Quiet after our own timeout.
    drought_own_s: int = 240
    drought_critical_s: int = 360
    drought_rival_s: int = 210
    drought_fg_s: int = 180
    after_timeout_quiet_s: int = 60
    long_run_net: int = 10
    long_run_window_s: int = 300
    own_run_net: int = 8
    flow_window_s: int = 180
    rival_orb_n: int = 3
    tov_points_n: int = 6
    tov_points_horizon_s: int = 8
    rival_tov_n: int = 4
    # Revised rules (issue #241). Fouls: three personal fouls are a risk only with more than this left in the game. Bonus: seconds
    # left in the period above which being in bonus is critical / a warning. Rival fouls: average seconds of an important rival
    # and the z of free-throw rate from which an own player is the one who draws contact. Turnovers: from this many of one player
    # he is named. Fatigue: index from which it is critical. Lever: the step (pts/100) it must worsen to be said again.
    foul_min_left_s: int = 360
    foul_quiet_last_s: int = 40   # #403: no foul-trouble alert (own, rival, rival pair) in the last seconds of the GAME: there is no time left to use it
    bonus_long_left_s: int = 300
    bonus_short_left_s: int = 120
    rival_important_avg_min_s: int = 1200
    contact_ftr_z: float = 0.5
    contact_min_ft_pct: float = 0.65   # #698: whoever draws the contact must also convert from the line (shrunk % of the package)
    turnover_player_min: int = 3
    fatigue_critical_index: float = 95.0
    lever_step_pts100: float = 5.0
    # Players (issue #244): a streak is this many points in the window or this many baskets in a row; a rival depends on one
    # player above this share of his points (with this minimum); an own player is cold with at least this many attempts, an
    # eFG at most this, and a volume this many times above his usual; the rival's key players (by production) and the fouls
    # from which the key player coming back is a warning.
    hot_player_pts: int = 7
    hot_player_window_s: int = 180
    hot_player_row: int = 3
    dependence_share: float = 0.40
    dependence_min_pts: int = 12
    cold_player_min_fga: int = 6
    cold_player_max_efg: float = 0.30
    cold_player_volume_ratio: float = 1.5
    rival_key_n: int = 1
    key_return_pf: int = 3
    # Sanctions and the finish (issue #245): the timeout budget is warned from this many seconds left of the 4th period, the rival
    # without timeouts is pressed with at most this margin, and two rivals with this many fouls on court are attacked.
    timeout_budget_s: int = 240
    timeout_pressure_margin: int = 10
    # First half (issue #427): from this many seconds left of the 2nd period the timeouts that are still there are warned as lost at the break.
    half_close_s: int = 120
    rival_pair_pf: int = 3
    rival_pair_gap_s: int = 300           # a new pair of rivals is not said within this many game seconds of the previous one (22/10/2026: 61 % repeated)
    # The finish and the pace (issue #246). Advantage: points up with less than these seconds left of the 4th period.
    advantage_margin: int = 10
    advantage_remaining_s: int = 300
    # Pace advice (#401, provisional): only in the last ``pace_max_left_s`` of the game (6:00) and when the pace lever of the win
    # probability (estimated possessions left, estimated net rating and the score) is worth at least ``pace_min_gain`` of probability.
    pace_max_left_s: int = 360
    # The free-throw reminder of a close finish (#489): said again every this many game-seconds (and at once when who is on court changes).
    closing_ft_every_s: int = 60
    pace_min_gain: float = 0.01
    # Summary of a quarter (the keys, in priority order): turnovers and rival offensive rebounds worse by this much, a rival scorer
    # with this many points, own free throws / threes / field goals poor with at least this many attempts, rival threes hot, team fouls.
    summary_tov_diff: int = 3
    summary_orb_diff: int = 3
    summary_scorer_pts: int = 8
    summary_ft_min_att: int = 4
    summary_3p_min_att: int = 5
    summary_3p_max_pct: float = 0.25
    summary_rival_3p_min_pct: float = 0.45
    summary_fg_min_att: int = 10
    summary_fg_max_efg: float = 0.35
    summary_fouls: int = 5
    summary_foul_trouble_pf: int = 2          # the players with at least this many fouls are named next to the team fouls (#487)
    # Positive keys (#402, provisional): a comeback (the worst deficit of the game so far was at least this many points and we won back at
    # least as many since) and a clearly won period (net points of the summarised period; said only if the list has room).
    summary_comeback_deficit: int = 8
    summary_comeback_recovery: int = 8
    summary_period_net: int = 8
    summary_collapse_drop: int = 10   # the complement of the comeback: the net score fell this much from its best point within the period
    # The summary is also delivered up to this many seconds into the next period if the feed skipped the end of the previous one.
    summary_grace_s: int = 60
    # The cause of a lead or a deficit (#485, provisional): the period was won or lost by at least ``summary_cause_net`` points, both teams took at least
    # ``summary_cause_min_fga`` shots, and a Four Factors factor went ``summary_cause_z`` standard deviations (of the length of the period) beyond what is usual.
    summary_cause_net: int = 5
    summary_cause_min_fga: int = 8
    summary_cause_z: float = 1.0
    # Volume of threes (issue #291): the share of the team's shots that are threes is this far above its habitual one, with at least
    # this many field-goal attempts and a three-point percentage of at most this; it is said once per block of this many threes.
    three_volume_margin: float = 0.10
    three_volume_min_fga: int = 12
    three_volume_max_pct: float = 0.25
    three_volume_block: int = 8
    # Quintets and plus/minus (issue #248): the quintet on court is this many points down (net) after this many seconds together;
    # its season row of the package is shown from this many seconds together; a player is this many points down in his stint of at
    # least this many seconds.
    lineup_net: int = 6
    lineup_min_s: int = 180
    lineup_season_min_s: int = 600
    pm_player_net: int = 8
    pm_player_min_s: int = 240
    pm_player_gap: int = 3
    # Zones of our team and the rival's defence (issue #247): a zone the rival concedes this many points per shot above the league, with
    # at least this many of our own shots there to confirm it; a rival player hot from a zone (attempts, makes, points per shot);
    # the difference in points in the paint that is worth saying.
    zone_concede_excess: float = 0.15
    zone_confirm_attempts: int = 3
    zone_player_min_attempts: int = 4
    zone_player_min_makes: int = 3
    zone_player_pps: float = 1.5
    paint_diff: int = 14
    # P5 (issue #249): a rival basket within this many seconds of its timeout "follows" it; it is said when that happened after at
    # least ``timeout_score_n`` of at least ``timeout_score_min`` timeouts.
    timeout_score_window_s: int = 30
    timeout_score_n: int = 2
    timeout_score_min: int = 2
    # J8 (issue #251): an own player with at least this many offensive rebounds and this many above what her minutes give. G4 (issue
    # #252): at least this many made baskets with an assist share at or below this.
    orb_player_min: int = 3
    orb_player_excess: float = 2.0
    static_min_fgm: int = 10
    static_ast_share: float = 0.35
    # P6 (issue #250): the first/last seconds of a quarter that count, the accumulated net points against and the number of negative
    # quarters needed. C2 (issue #253): the deficit and the game time left (seconds) from which the comeback plan is said, and the net
    # points per possession from which normal play is not enough.
    edge_window_s: int = 120
    edge_net: int = 6
    edge_min_periods: int = 2
    comeback_margin: int = 8
    comeback_every_s: int = 360           # the plan is said once per block of this many seconds of the last period (was 240: 49 % repeated, 22/10/2026)
    comeback_left_s: int = 600
    comeback_hard: float = 0.5
    comeback_max_need: float = 1.5   # above this many net points per possession the comeback is not a plan: nothing is said
    # Timeout review (23/10/2026, provisional): the window around a timeout, the net points of a run against the team that called it, the turnovers, drought and fouls that
    # explain it, how recent a timeout must be to be reviewed and what counts as «it worked».
    timeout_review_window_s: int = 120
    timeout_run_net: int = 6
    timeout_tov_n: int = 3
    timeout_drought_s: int = 90
    conflict_window_s: int = 300            # an alert with the opposite stance on a topic (pace, rotation) waits this long after the one it contradicts (#568)
    log_lag_max_s: int = 90                 # game seconds a rule of recent actions waits for the log to reach the scoreboard (#564)
    timeout_scoring_n: int = 3              # baskets of the other team, at this accuracy, in the window before a timeout (#565)
    timeout_scoring_pct: float = 0.75
    timeout_deficit: int = 6                # a team this far behind in the game calls the timeout because of the score when the window says nothing else
    timeout_last_possession_s: int = 45
    timeout_good_net: int = 4
    timeout_shots_min: int = 5
    timeout_efg_good: float = 0.55
    timeout_efg_bad: float = 0.35
    timeout_fresh_s: int = 300
    timeout_followup_min_s: int = 30
    timeout_followup_net: int = 3
    timeout_rival_answer_net: int = 4
    # Team fouls: the next foul after this many in a period puts the opponent in the bonus.
    team_foul_bonus: int = 4
    # Scoring run against us: opponent points since our last one, inside the window (#1450).
    run_points: int = 7
    run_critical_points: int = 9
    run_window_s: int = 150
    # Own turnovers inside the window.
    turnover_streak: int = 5
    turnover_window_s: int = 300
    # Fatigue index (0-100): weighted mix of stint length, minutes pace and projected minutes.
    fatigue_alert_index: float = 80.0
    fatigue_warning_index: float = 80.0   # from here fatigue is a warning; between alert and warning it is context
    fatigue_rearm_s: int = 240            # no longer used by the rule since #241 (kept: a package may carry it)
    fatigue_default_avg_stint_s: int = 300      # a player without a trusted baseline (#479: 5:00; 7:00 never alerted with baselines of one game)
    fatigue_weight_stint: float = 40.0
    fatigue_weight_minutes: float = 35.0
    fatigue_weight_projection: float = 25.0
    fatigue_stint_full_ratio: float = 2.0      # stint / usual stint at which the component maxes out
    fatigue_minutes_full_ratio: float = 1.5    # minutes / expected minutes at this point
    fatigue_projection_full_excess: float = 0.25  # projected minutes above the p90, as a fraction
    fatigue_min_elapsed_s: int = 600           # minutes-based components need this much game
    # A baseline of fewer games or stints than this is not trusted (the default stint is used and the minutes components are left out), and an
    # absolute floor on court: no fatigue alert below the first, no critical one below the second (issue #479).
    fatigue_min_games: int = 3
    fatigue_min_stints: int = 8
    fatigue_floor_warning_s: int = 300
    fatigue_floor_critical_s: int = 420
    # Four Factors (Oliver): enough possessions to trust the game, expected net rating per
    # unit of the weighted score (placeholder until calibrated), smallest lever worth a call.
    ff_min_possessions: float = 15.0
    ff_beta: float = 9.0
    ff_lever_min_pts100: float = 3.0
    ff_lever_gap_s: int = 300             # two lever alerts at least this far apart (game seconds); a change waits and is said then if it still holds (22/10/2026: 1.1/10 min, 55 % repeated)
    ff_lever_rearm_s: int = 600           # no longer used by the rule since #241 (kept: a package may carry it)
    # Recommender: widest role gap accepted, weight of that gap in the ranking, how much the
    # quintet's rebounding/creation/spacing/interior may drop (sum of z), results per advice.
    rec_max_role_distance: float = 3.0
    rec_distance_weight: float = 0.5
    rec_balance_tolerance: float = 1.5
    rec_max_results: int = 3
    # Quintets of the package in the recommender (#132): the net rating per 40 min of the quintet a swap makes is shrunk to zero by this
    # many seconds together, and each shrunk point moves the score (sigma) by this weight. Needs ``rec_lineup_min_s`` together.
    # Together time a quintet needs to count: at least ``rec_lineup_min_s`` and at least this share of the minutes the own team has played
    # in the season (``rec_lineup_min_share`` of games played x 40 min; adaptive: the more games, the more a quintet must have played).
    rec_lineup_min_s: int = 120
    rec_lineup_min_share: float = 0.01
    rec_lineup_prior_s: int = 1800
    rec_lineup_weight: float = 0.03
    rec_min_lever_gain: float = 0.5   # smallest improvement (sigma) worth proposing for a lever
    # Rival players producing far above their season rate: minutes needed, excess in Poisson
    # standard deviations over the expected count, and the minimum count per metric.
    rival_min_seconds: int = 240
    rival_sigma: float = 2.0
    rival_min_pts: int = 10
    rival_min_orb: int = 3
    rival_min_stl: int = 3
    rival_min_ast: int = 4
    rival_min_fg3m: int = 3
    rival_min_fta: int = 5
    # Rival shot zones (by family): attempts/makes and points-per-shot excess for the efficiency
    # alert; attempts, share and share excess for the volume alert; prior weight in attempts.
    zone_min_attempts: int = 7
    zone_min_makes: int = 3
    zone_pps_excess: float = 0.7
    zone_min_share_attempts: int = 8
    zone_share: float = 0.35
    zone_share_excess: float = 0.15
    zone_shrink_n0: float = 20.0
    # Diagnosis of a run or a drought (windows.run_causes): events of one kind needed to count as a cause, and how
    # many causes are said at most.
    cause_min_count: int = 2
    cause_max: int = 3
    # Game pace (possessions per 40 min): minimum game time before the pace, its projection and its +/- are
    # trusted (the extrapolation is very noisy in the first minutes: 45 vs 69 possessions at 3 min in a real game).
    pace_min_elapsed_s: int = 300
    # Win probability (#254; the defaults, for a package that does not say its gender: see WP_BY_GENDER for the calibrated families, #567): spread of the final margin of a
    # whole game (points), prior weight in possessions of the pre-game expectation against what the game shows, and
    # home court in points per 100 possessions.
    wp_sigma: float = 12.0
    wp_n0: float = 120.0
    wp_home_adv: float = 4.0
    # The end (#1446, 4,148 games): with ``wp_end_s`` or less left of the game or of an overtime the model counts who has the ball (``wp_ball_pts`` points), the free throws that wait (each at
    # ``wp_ft_pct``), a spread of its own (``wp_end_sd`` points: the last possessions are not like the others) and the overtime a tie brings. The ball and the spread fade away in the last
    # ``wp_end_fade_s`` (0: they count whole to the last second). ``wp_end_s = 0`` leaves only the clock at zero, where the free throws that wait decide.
    wp_end_s: int = 120
    wp_ball_pts: float = 0.5
    wp_ft_pct: float = 0.72
    wp_end_sd: float = 1.0
    wp_end_fade_s: int = 8
    # Levers (#256, #1447). A factor is one, in the list and in the alert, when it has cost at least ``lever_min_cost_pts`` points (2: as many alerts as before). What can still be won with it is the part of its deviation
    # that lasts, possessions / (possessions + n0), measured between halves in 9,818 team-games; the free throws have no n0 because theirs corrects itself. The pace is tried ``wp_pace_change``
    # faster or slower and listed from ``wp_lever_min_gain`` of probability.
    lever_min_cost_pts: float = 2.0
    wp_lever_n0_efg: float = 740.0
    wp_lever_n0_tov: float = 550.0
    wp_lever_n0_orb: float = 450.0
    wp_pace_change: float = 0.10
    wp_lever_min_gain: float = 0.01
    # Flip alert (#258): the probability of winning falls this much (0-1) within this many game-seconds. Provisional: to confirm with the
    # staff, and the probability itself is experimental in the app (#257).
    wp_flip_drop: float = 0.20
    wp_flip_window_s: int = 300
    # No timeout is proposed right after the own team called one (issue #318): window in game-seconds (0 = always propose).
    timeout_recent_s: int = 120
    # Fouls of who comes in (issue #317): in the first quarter this many personal fouls already make a player a risk (she does not come
    # in); from this many a proposal says "entra con N faltas".
    foul_risk_pf_first_period: int = 2
    foul_note_pf: int = 2
    # Prior weight (in possessions) of the season expectation per factor.
    ff_n0_efg: float = 40.0
    ff_n0_tov: float = 25.0
    ff_n0_orb: float = 30.0
    ff_n0_ftr: float = 40.0

    @classmethod
    def from_dict(cls, overrides: Optional[Dict[str, Any]]) -> "RuleConfig":
        """Build from a package's ``rule_config``; unknown keys are ignored."""
        known = {f.name for f in fields(cls)}
        given = overrides or {}
        values = {**WP_BY_GENDER.get(str(given.get("gender") or ""), {}), **{k: v for k, v in given.items() if k in known}}
        off = values.get("rules_off")
        # JSON gives a list; the dataclass is frozen and hashable, so keep a tuple. Anything else is ignored.
        values["rules_off"] = tuple(str(r) for r in off) if isinstance(off, (list, tuple)) else ()
        return cls(**values)

    def enabled(self, rule_id: str) -> bool:
        return rule_id not in self.rules_off
