"""Foul rules (players and team): own fouls by risk, the bonus by time left, rival fouls with a concrete tactic."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .advice_types import Advice, RuleContext
from .clock import game_seconds_left
from .fouls import FOUL_OUT, bonus_fouls, bonus_scope, can_play, is_disqualified
from .lexicon import ending
from .proposals import tactic_proposal
from .rules_fouls import evaluate_player_fouls, game_end_quiet, warn_threshold


def _sent_off(pid: str, p: Dict[str, Any], ctx: RuleContext, period: int) -> Advice:
    """An own player out by sanction before her fifth foul: nothing to manage, the lineup has to be rebuilt (#1445)."""
    return Advice(
        key=f"foul:{pid}:disqualified", id="foul_trouble", severity="warning", category="faltas",
        message=f"{p['name']}: descalificad{ending(ctx.config)}. Reorganizar el quinteto.",
        evidence={"player_id": pid, "team_id": p["team_id"], "pf": p["pf"], "period": period, "disqualified": True})


def foul_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    """Own players close to fouling out, or out."""
    period, out = snap["period"], []
    left = game_seconds_left(period, snap["remaining"])
    if game_end_quiet(snap, ctx.config.foul_quiet_last_s):
        return out   # #403: nothing is gained by saying it with this little game left
    for pid, p in snap["players"].items():
        if p["team_id"] != ctx.own_team_id:
            continue
        if is_disqualified(p) and p["pf"] < FOUL_OUT:
            out.append(_sent_off(pid, p, ctx, period))
            continue
        alert = evaluate_player_fouls(pid, p["name"], p["pf"], period, seconds_left=left,
                                      min_left_s=ctx.config.foul_min_left_s, early_notice=True, config=ctx.config)
        if alert:
            out.append(Advice(
                key=f"foul:{pid}:{p['pf']}", id="foul_trouble", severity=alert.severity,
                category="faltas", message=alert.message,
                evidence={"player_id": pid, "team_id": p["team_id"], "pf": p["pf"], "period": period},
            ))
    return out


def _contact_player(snap: Dict[str, Any], ctx: RuleContext) -> Optional[Dict[str, Any]]:
    """The own player on court who draws contact (free-throw rate z above the threshold) AND converts from the line (percentage above the minimum),
    the best product of both (#698); a package without percentages ranks by contact alone. None when nobody does both."""
    best = None
    for pid, p in snap["players"].items():
        if p["team_id"] != ctx.own_team_id or not p["on_court"]:
            continue
        base = ctx.baselines.get(pid) or {}
        ftr, ft_pct = (base.get("z") or {}).get("ftr"), base.get("ft_pct")
        if ftr is None or ftr < ctx.config.contact_ftr_z or (ft_pct is not None and ft_pct < ctx.config.contact_min_ft_pct):
            continue
        score = ftr * (ft_pct if ft_pct is not None else 1.0)
        if best is None or score > best[0]:
            best = (score, pid, p["name"].strip(), ft_pct)
    return {"player_id": best[1], "name": best[2], "ft_pct": None if best[3] is None else round(100 * best[3])} if best else None


def _attack_proposal(contact: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if contact is None:
        return [tactic_proposal("Atacar el aro y forzar el contacto")]
    shooting = "" if contact["ft_pct"] is None else f" ({contact['ft_pct']} % en tiros libres)"
    return [tactic_proposal(f"Balón a {contact['name']}, que provoca contacto{shooting}", contact["player_id"], contact["name"])]


def rival_foul_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    """Rival players in foul trouble: an opportunity to attack them. An important rival is a warning; the ball goes to
    the own player who draws the most contact (issue #241, R8)."""
    period, out = snap["period"], []
    if game_end_quiet(snap, ctx.config.foul_quiet_last_s):
        return out   # #403
    contact = _contact_player(snap, ctx)
    for pid, p in snap["players"].items():
        pf = p["pf"]
        if p["team_id"] == ctx.rival_team_id and can_play(p) and pf >= warn_threshold(period):
            important = ((ctx.rival_baselines.get(pid) or {}).get("avg_min") or 0) >= ctx.config.rival_important_avg_min_s
            message = f"Rival {p['name']} con {pf} faltas personales."
            out.append(Advice(
                key=f"rfoul:{pid}:{pf}", id="rival_foul_trouble", severity="warning" if important else "info", category="faltas",
                message=message,
                evidence={"player_id": pid, "team_id": p["team_id"], "pf": pf, "period": period, "important": important},
                proposal=_attack_proposal(contact),
            ))
    return out


def _bonus_severity(count: int, limit: int, remaining: int, cfg: Any) -> str:
    """Own team: the longer we would be in bonus the more serious (issue #241, F3)."""
    if count == limit:     # the next foul puts the rival in the bonus
        return "warning" if remaining > cfg.bonus_short_left_s else "info"
    if remaining > cfg.bonus_long_left_s:
        return "critical"
    return "warning" if remaining > cfg.bonus_short_left_s else "info"


def team_fouls_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    period, limit, out = snap["period"], ctx.config.team_foul_bonus, []
    contact, scope = _contact_player(snap, ctx), bonus_scope(period)
    for team_id, own in ((ctx.own_team_id, True), (ctx.rival_team_id, False)):
        team = snap["teams"].get(team_id) if team_id else None
        count = bonus_fouls((team or {}).get("fouls_by_period"), period)
        if count < limit:
            continue
        evidence = {"team_id": team_id, "team_fouls": count, "period": period}
        if own:
            msg = f"Equipo con {count} faltas {scope}: " + ("el rival entra en bonus con la siguiente." if count == limit else "el rival ya está en bonus, evitar faltas.")
            out.append(Advice(key=f"bonus:{team_id}:{period}", id="team_fouls_bonus",
                              severity=_bonus_severity(count, limit, snap["remaining"], ctx.config),
                              category="faltas", message=msg, evidence=evidence))
        else:
            msg = f"Rival con {count} faltas de equipo {scope}: " + ("su siguiente falta da tiros libres." if count == limit else "ya estamos en bonus, atacar el aro.")
            out.append(Advice(key=f"rbonus:{team_id}:{period}", id="rival_near_bonus", severity="info",
                              category="faltas", message=msg, evidence=evidence,
                              proposal=_attack_proposal(contact)))
    return out
