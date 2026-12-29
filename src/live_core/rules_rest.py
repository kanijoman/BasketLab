"""Rest for the key players in a decided game (issue #273) and not in a close finish (``key_bench_rule``, issue #1449).

In phase ``decided`` the result will not change: the important players (many minutes on average and today) can rest and
the lowest profiles can play. Winning it is a warning; losing it is information with another text (some coaches prefer to
keep their best players on court). One alert per important player and game. The category ``descanso`` is not shifted by the
phase (``game_context.PHASE_SHIFT``): the severity here is the one the rule means.

``own_key_bench`` is the other way round: the game is close, little is left and one of our two key players (``key_players``) is
on the bench. It is a warning, or information with four fouls (the coach is saving her). Once per player and period.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .advice_types import Advice, RuleContext
from .clock import clock_text, game_seconds_left
from .fouls import can_play
from .game_context import game_phase
from .key_players import key_players
from .lexicon import jugador
from .proposals import tactic_proposal
from .rules_fouls import CRITICAL_PF
from .scoresheet import is_basic
from .windows import player_name


def _played(seconds: int) -> str:
    return "sin minutos hoy" if seconds <= 0 else f"{seconds // 60} min hoy"


def _is_important(pid: str, player: Dict[str, Any], ctx: RuleContext) -> bool:
    avg = (ctx.baselines.get(pid) or {}).get("avg_min") or 0
    return avg >= ctx.config.rest_important_avg_min_s and player["minutes"] >= ctx.config.rest_important_today_s


def _message(name: str, today: int, entry: Dict[str, Any], margin: int) -> str:
    came_in = f"{entry['in_name']} ({_played(entry['minutes_today_s'])})"
    if margin > 0:
        return f"Partido decidido (+{margin}): descansa a {name} ({_played(today)}) y da minutos a {came_in}."
    return (f"Partido decidido ({margin}): si el cuerpo técnico da el partido por perdido, {name} ({_played(today)}) "
            f"puede descansar y entrar {came_in}.")


def rest_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    cfg, recommender = ctx.config, ctx.recommender
    if recommender is None or not cfg.enabled("game_context"):
        return []
    context = game_phase(snap, ctx.own_team_id, ctx.rival_team_id, cfg)
    if context["phase"] != "decided":
        return []
    margin = context["margin"]
    important = sorted(
        ((pid, p) for pid, p in snap["players"].items()
         if p["team_id"] == ctx.own_team_id and p["on_court"] and _is_important(pid, p, ctx)),
        key=lambda item: (-item[1]["minutes"], item[0]))
    out: List[Advice] = []
    taken: List[str] = []        # each alert brings in somebody different
    for pid, p in important:
        proposal = recommender.suggest_rest(snap, pid, exclude=taken)
        if not proposal:
            continue
        taken.append(proposal[0]["in_id"])
        out.append(Advice(
            key=f"rest:{pid}", id="rest_starters", severity="warning" if margin > 0 else "info", category="descanso",
            message=_message(p["name"].strip(), p["minutes"], proposal[0], margin),
            evidence={"player_id": pid, "team_id": p["team_id"], "margin": margin, "minutes_s": p["minutes"],
                      "in_id": proposal[0]["in_id"]},
            proposal=proposal))
    return out


def _close_finish(snap: Dict[str, Any], ctx: RuleContext) -> Optional[int]:
    """The margin from our side with ``key_bench_left_s`` or less to play and a close score, else None."""
    score, left = snap.get("score") or {}, game_seconds_left(snap["period"], snap["remaining"])
    if ctx.own_team_id not in score or ctx.rival_team_id not in score or not 0 < left <= ctx.config.key_bench_left_s:
        return None
    margin = score[ctx.own_team_id] - score[ctx.rival_team_id]
    return margin if abs(margin) <= ctx.config.close_margin else None


def key_bench_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    margin = _close_finish(snap, ctx)
    if margin is None:
        return []
    out: List[Advice] = []
    key = key_players(snap, ctx.own_team_id, ctx.baselines, ctx.config.key_bench_n, basic=ctx.basic_season or is_basic(snap))
    for pid in key:
        p = snap["players"][pid]
        seated = snap["elapsed"] - p["left_at"] if "left_at" in p else 0
        if seated < ctx.config.key_bench_s or not can_play(p):
            continue
        name, at_risk = player_name(p), p["pf"] == CRITICAL_PF
        if at_risk:
            proposal = [tactic_proposal("Elegir el momento de su vuelta: está a una falta de la eliminación", pid, name)]
        else:
            proposal = (ctx.recommender.suggest_return(snap, pid, keep=key) if ctx.recommender else []) or [tactic_proposal("Valorar que vuelva a pista", pid, name)]
        out.append(Advice(
            key=f"key_bench:{pid}:{snap['period']}", id="own_key_bench", severity="info" if at_risk else "warning", category="descanso",
            message=(f"Final igualado ({margin:+d} a {clock_text(snap['remaining'])}): {name}, {jugador(ctx.config)} clave, lleva {clock_text(seated)} en el banquillo"
                     f"{f' con {CRITICAL_PF} faltas' if at_risk else ''}."),
            evidence={"player_id": pid, "team_id": p["team_id"], "pf": p["pf"], "bench_s": seated, "margin": margin, "remaining_s": snap["remaining"]},
            proposal=proposal))
    return out
