"""Rival run and own turnovers (issue #241, R1 and R3), read from the event log with ``windows``.

* ``rival_run`` (#1450): the points of the rival since our last one, within ``run_window_s``: a warning from ``run_points``, critical from ``run_critical_points``; says why
  (``windows.run_causes``) and proposes a timeout if there are any left. Each run (it starts at our last point) is said once per level, and not again as a warning when fewer of the
  points of a critical one are left in the window (``ctx.memory``).
* ``turnover_streak``: ``turnover_streak`` own turnovers in ``turnover_window_s``, not before the start of the quarter (feedback 0.5.2); proposes a timeout, names the player who
  concentrates them (``turnover_player_min`` or more) and proposes taking him off the ball handling.

Neither repeats by time (a streak of turnovers is said once per ``timeouts.episode``: the stretch since our last timeout of the period), and both stay silent in the minute after
our own timeout (``after_timeout_quiet_s``).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .advice_types import Advice, RuleContext
from .clock import clock_text, period_start
from .proposals import stop_proposal, tactic_proposal, timeout_proposal
from .score_text import plain_score
from .timeouts import episode, timeout_within, timeouts_left
from .windows import names_of, quarter_log, recent_text, run_causes, run_start, unanswered_run, window_stats


def _run_level(points: int, cfg: Any) -> Optional[str]:
    return "critical" if points >= cfg.run_critical_points else "warning" if points >= cfg.run_points else None


def run_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    if not ctx.rival_team_id or timeout_within(snap, ctx.own_team_id, ctx.config.after_timeout_quiet_s):
        return []
    cfg, now, log, period = ctx.config, snap["elapsed"], quarter_log(snap), snap.get("period", 1)
    since, start = unanswered_run(log, ctx.own_team_id, now, period_start(period), cfg.run_window_s)
    own, rival = (window_stats(log, team, start, now) for team in (ctx.own_team_id, ctx.rival_team_id))
    level, run = _run_level(rival["pts"], cfg), (period, since)
    if level is None or (level == "warning" and ctx.memory.get("critical_run") == run):
        return []
    if level == "critical":
        ctx.memory["critical_run"] = run
    causes, lasted = "; ".join(c["text"] for c in run_causes(own, rival, names_of(snap), cfg)), min(now - since, cfg.run_window_s)
    return [Advice(
        key=f"rival_run:{period}:{since}:{level}", id="rival_run", severity=level, category="gestion",
        message=f"Parcial de {plain_score(snap, ctx.own_team_id, 0, rival['pts'])} en contra en {clock_text(lasted)}{f' ({causes})' if causes else ''}.",
        evidence={"rival_points": rival["pts"], "own_points": 0, "window_s": lasted, "net": rival["pts"], "causes": causes},
        proposal=[stop_proposal(timeouts_left(snap, ctx.own_team_id))],
    )]


def turnover_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    cfg, now = ctx.config, snap["elapsed"]
    if timeout_within(snap, ctx.own_team_id, cfg.after_timeout_quiet_s):
        return []
    start = run_start(snap, cfg.turnover_window_s)          # it does not cross the change of quarter (feedback 0.5.2)
    own = window_stats(quarter_log(snap), ctx.own_team_id, start, now)
    if own["tov"] < cfg.turnover_streak:
        return []
    main = max(sorted(own["tov_by_player"].items()), key=lambda kv: kv[1], default=(None, 0))
    named = main[0] is not None and main[1] >= cfg.turnover_player_min
    name = names_of(snap).get(main[0], main[0]) if named else ""
    left = timeouts_left(snap, ctx.own_team_id)
    proposal: List[Dict[str, Any]] = [timeout_proposal(left)] if left > 0 else []
    if named:
        proposal.append(tactic_proposal(f"Sacar a {name} del manejo del balón", main[0], name))
    return [Advice(
        key=f"tov_streak:{episode(snap, ctx.own_team_id)}", id="turnover_streak", severity="warning", category="gestion",
        message=f"{own['tov']} pérdidas propias {recent_text(snap, cfg.turnover_window_s, f'{main[1]} de {name}' if named else '')}. Asegurar el balón.",
        evidence={"turnovers": own["tov"], "window_s": now - start, "main_player_id": main[0] if named else None},
        proposal=proposal,
    )]
