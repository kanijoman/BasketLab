"""Sanctions and fouls in the finish (issue #245): F1, F4 and V2.

* F1 ``disqualification``: a player with one flagrant (or unsportsmanlike) foul or one technical of category 1 is one sanction away from being disqualified
  (FIBA: two flagrant, two technicals of category 1, or one of each; see ``fouls``). For an own player it is a warning (defend without risk); for a
  rival it is information (he can be provoked). The counters come from ``state`` (``unsportsmanlike``, flagrant ones included, and ``technical`` of each
  player). A technical of the coach or the bench is nobody's.
* F4 ``key_fouls_close``: a key own player (``rest_important_avg_min_s`` of average minutes) with four fouls in a close finish:
  defend without risk. The closing phase raises it one level (``game_context``).
* V2 ``rival_foul_pair``: two or more rival players with ``rival_pair_pf`` or more fouls on court: attack them.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .advice_types import Advice, RuleContext
from .fouls import can_play, is_disqualified
from .game_context import game_phase
from .lexicon import ending
from .proposals import tactic_proposal
from .rules_fouls import CRITICAL_PF, game_end_quiet
from .windows import player_name

_HOW_MANY = {2: "Dos", 3: "Tres", 4: "Cuatro", 5: "Cinco"}


def disqualification_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    out = []
    for pid, p in snap["players"].items():
        unsports, technical = p.get("unsportsmanlike", 0), p.get("technical", 0)
        if unsports + technical != 1 or is_disqualified(p) or p["team_id"] not in (ctx.own_team_id, ctx.rival_team_id):
            continue
        own = p["team_id"] == ctx.own_team_id
        kind = "técnica" if technical else "flagrante" if p.get("flagrant") else "antideportiva"
        evidence = {"player_id": pid, "team_id": p["team_id"], "unsportsmanlike": unsports, "technical": technical}
        if own:
            message = f"{player_name(p)}: tiene una falta {kind}: otra más y queda descalificad{ending(ctx.config)}."
            proposal = [tactic_proposal(f"Evitar la falta de {player_name(p)}: defender sin riesgo", pid, player_name(p))]
        else:
            message = f"Rival {player_name(p)} tiene una falta {kind}: otra más y queda descalificad{ending(ctx.config)}."
            proposal = [tactic_proposal(f"Atacar a {player_name(p)}: una sanción más y se va", pid, player_name(p))]
        out.append(Advice(
            key=f"sanction:{pid}:{unsports}{technical}", id="disqualification_risk", severity="warning" if own else "info",
            category="faltas", message=message, evidence=evidence, proposal=proposal))
    return out


def key_fouls_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    cfg = ctx.config
    if not cfg.enabled("game_context") or game_phase(snap, ctx.own_team_id, ctx.rival_team_id, cfg)["phase"] != "close_late":
        return []
    out = []
    for pid, p in snap["players"].items():
        if p["team_id"] != ctx.own_team_id or not p["on_court"] or p["pf"] != CRITICAL_PF or not can_play(p):
            continue
        if ((ctx.baselines.get(pid) or {}).get("avg_min") or 0) < cfg.rest_important_avg_min_s:
            continue
        out.append(Advice(
            key=f"key_fouls:{pid}", id="key_fouls_close", severity="warning", category="faltas",
            message=f"{player_name(p)} (clave) con 4 faltas en el cierre igualado.",
            evidence={"player_id": pid, "team_id": p["team_id"], "pf": p["pf"]},
            proposal=[tactic_proposal(f"Defender sin riesgo con {player_name(p)}: sin faltas innecesarias", pid, player_name(p))]))
    return out


def rival_pair_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    if not ctx.rival_team_id or game_end_quiet(snap, ctx.config.foul_quiet_last_s):
        return []        # #403: no foul alert with this little game left
    pair = sorted((pid, p) for pid, p in snap["players"].items()
                  if p["team_id"] == ctx.rival_team_id and p["on_court"] and can_play(p) and p["pf"] >= ctx.config.rival_pair_pf)
    if len(pair) < 2:
        return []
    names = ", ".join(player_name(p) for _, p in pair)
    key = "rival_pair:" + ":".join(pid for pid, _ in pair)
    last = ctx.memory.get("rival_pair")
    if last and last["key"] != key and snap["elapsed"] - last["at"] < ctx.config.rival_pair_gap_s:
        return []        # another pair too soon after the last one: it waits (a third foul changes the pair all the time)
    if not last or last["key"] != key:
        ctx.memory["rival_pair"] = {"key": key, "at": snap["elapsed"]}
    return [Advice(
        key=key, id="rival_foul_pair", severity="warning", category="faltas",
        message=f"{_HOW_MANY.get(len(pair), len(pair))} rivales con {ctx.config.rival_pair_pf} o más faltas en pista ({names}).",
        evidence={"player_ids": [pid for pid, _ in pair], "team_id": ctx.rival_team_id},
        proposal=[tactic_proposal(f"Atacar a {names}, que acumulan faltas")])]
