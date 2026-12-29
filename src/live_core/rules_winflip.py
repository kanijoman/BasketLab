"""Flip of the win probability (issue #258), W1 ``win_flip``.

The probability of winning falls ``wp_flip_drop`` (20 points) or more within ``wp_flip_window_s`` (5 minutes): a warning with the
main lever of the win probability (#256) and, for a Four Factors lever, the recommender's proposal (``AdviceEngine._with_proposal``); a lever whose points are lost
in our defence (``side``, #586) says the defence's action and its proposal looks for defenders (feedback 0.5.2).
The rule remembers the probability of every evaluation in ``ctx.memory`` and compares the current one with the highest of the
window (the text says how long ago that was the last time, #1445), so a fall spread over more than the window says nothing, and the same fall is said once (``rearm_s`` is the window: it
cannot repeat while the high point is still inside it). The probability is experimental (#257): the threshold is provisional.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .advice_types import Advice, RuleContext
from .clock import clock_text
from .rules_four_factors import lever_words

_PACE_TEXT = {"up": "subir el ritmo", "down": "bajar el ritmo"}


def _remember(ctx: RuleContext, now: int, p: float) -> List[List[float]]:
    """The probability history of this game, without what is older than the window or later than ``now`` (a replay that went back)."""
    history: List[List[float]] = ctx.memory.setdefault("win_history", [])
    while history and history[-1][0] >= now:
        history.pop()
    history.append([now, p])
    window = ctx.config.wp_flip_window_s
    while history and now - history[0][0] > window:
        history.pop(0)
    return history


def pace_reason_text(lever: Dict[str, Any]) -> str:
    """Why the pace is advised when the recent pace decided it (#488): «el ritmo subió (+9) y nos perjudicó (-8 en los últimos minutos)»."""
    reason = lever.get("reason")
    if not reason:
        return ""
    moved = "subió" if reason["faster"] else "bajó"
    effect = "nos favoreció" if reason["kind"] == "benefit" else "nos perjudicó"
    return f"el ritmo {moved} ({reason['change']:+.0f}) y {effect} ({reason['net']:+d} en los últimos minutos)"


def _lever_text(lever: Optional[Dict[str, Any]]) -> str:
    """The main lever as a DIAGNOSIS of what is going on, with no promised gain: what a factor shows in the game does not predict the next minutes (study of #567)."""
    if lever is None:
        return ""
    if lever["id"] == "pace":
        why = pace_reason_text(lever)
        return f" Palanca principal: {_PACE_TEXT.get(lever.get('direction'), 'cambiar el ritmo')}{' (' + why + ')' if why else ''}."
    title, action = lever_words(lever["id"], lever.get("side"))      # the defence's action when the points are lost in our defence (feedback 0.5.2)
    return f" Palanca principal: {title.lower()}. {action}"


def win_flip_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    model = ctx.win_prob
    if model is None:
        return []
    four_factors = ctx.model.evaluate(snap) if ctx.model is not None else None
    current = model.evaluate(snap, four_factors)
    if current is None:
        return []
    at, before = max(_remember(ctx, snap["elapsed"], current["p"]), key=lambda said: (said[1], said[0]))
    drop = before - current["p"]
    if drop < ctx.config.wp_flip_drop:
        return []
    levers = model.levers(snap, four_factors)
    lever, fall = levers[0] if levers else None, snap["elapsed"] - at
    return [Advice(
        key="win_flip", id="win_flip", severity="warning", category="probabilidad",
        message=(f"La probabilidad de victoria ha caído de {before:.0%} a {current['p']:.0%} en {clock_text(fall)} (estimación).{_lever_text(lever)}"),
        evidence={"p_before": round(before, 4), "p_now": current["p"], "drop": round(drop, 4), "fall_s": fall, "window_s": ctx.config.wp_flip_window_s,
                  "projected_margin": current["projected_margin"],
                  "lever": lever["id"] if lever else None, "lever_gain": lever["gain"] if lever else None,
                  **({"lever_direction": lever["direction"]} if lever and lever.get("direction") else {}),
                  **({"lever_side": lever["side"]} if lever and lever.get("side") else {})},
        rearm_s=ctx.config.wp_flip_window_s,
    )]
