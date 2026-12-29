"""Summary of the quarter and of the first half (issue #246, C3), delivered in the pause where latency does not matter.

At the end of the 1st, 2nd (halftime: the first half) and 3rd periods (``remaining == 0``) one alert of category ``resumen`` says
the score of the period, up to three keys and one or two adjustments. The keys are the first three that apply of a fixed list
(priority order below), so the summary is deterministic and a quiet period says so. #402: besides the weak points it has two positive
keys, a comeback (first) with its complement, a hard run conceded in the period, and a clearly won period (last, only if there is room). Thresholds are provisional, in ``RuleConfig``.

P6 (``period_edges``, issue #250) is delivered in the same pause: when the first ``edge_window_s`` (2:00) of the quarters played, or their
last ``edge_window_s``, add up to ``edge_net`` (6) points against or worse, with at least ``edge_min_periods`` (2) negative quarters,
it says so and asks to prepare the way out of the next quarter. Said once per kind and pause.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from .advice_types import Advice, RuleContext
from .clock import period_and_remaining, period_length, period_start
from .proposals import tactic_proposal
from .scoresheet import is_basic
from .summary_cause import cause_key, fouls_key
from .score_text import header_score, score_text
from .summary_pace import pace_facts, pace_key, pace_line
from .windows import of_periods, player_points, window_stats

_TITLES = {1: "Fin del 1.er cuarto", 2: "Descanso", 3: "Fin del 3.er cuarto"}
_ORDINALS = {1: "1.er", 2: "2.º", 3: "3.er"}


def _points(label: str, snap: Dict[str, Any], own_id: str, pair) -> str:
    """``marcador 21-13 (+8)``: a score of the game or of a period, with its difference, in the order of the scoreboard (issues #486, #560)."""
    return f"{label} {score_text(snap, own_id, pair[0], pair[1])}"

MAX_KEYS, MAX_ADJUSTMENTS = 3, 2

Facts = Dict[str, Any]
# (id, test) -> (key text, adjustment text) or None, in priority order
_Candidate = Callable[[Facts], Optional[Tuple[str, str]]]


def _pct(made: int, attempts: int) -> float:
    return made / attempts if attempts else 0.0


def _turnovers(f: Facts) -> Optional[Tuple[str, str]]:
    if not f["basic"] and f["own"]["tov"] - f["rival"]["tov"] >= f["cfg"].summary_tov_diff:
        return f"Pérdidas: {f['own']['tov']} vs {f['rival']['tov']}", "Asegurar el balón en la salida de pista"
    return None


def _rival_orb(f: Facts) -> Optional[Tuple[str, str]]:
    if f["rival"]["orb"] - f["own"]["orb"] >= f["cfg"].summary_orb_diff:
        return f"Rebotes ofensivos del rival: {f['rival']['orb']} vs {f['own']['orb']}", "Cerrar el rebote: bloqueo y balance"
    return None


def _rival_scorer(f: Facts) -> Optional[Tuple[str, str]]:
    name, pts = f["scorer"]
    if name and pts >= f["cfg"].summary_scorer_pts:
        return f"{name} anota {pts} puntos", f"Ayudas sobre {name}"
    return None


def _own_ft(f: Facts) -> Optional[Tuple[str, str]]:
    made, att = f["own"]["ft"]
    if att >= f["cfg"].summary_ft_min_att and _pct(made, att) <= f["cfg"].ft_cold_max_pct:
        return f"Tiros libres: {made}/{att}", "Balón a los buenos tiradores de tiros libres"
    return None


def _own_threes(f: Facts) -> Optional[Tuple[str, str]]:
    made, att = f["own"]["fg3"]
    if att >= f["cfg"].summary_3p_min_att and _pct(made, att) <= f["cfg"].summary_3p_max_pct:
        return f"Triples: {made}/{att}", "Más juego interior y menos triples"
    return None


def _rival_threes(f: Facts) -> Optional[Tuple[str, str]]:
    made, att = f["rival"]["fg3"]
    if att >= f["cfg"].summary_3p_min_att and _pct(made, att) >= f["cfg"].summary_rival_3p_min_pct:
        return f"Triples del rival: {made}/{att}", "Salir al tirador y cerrar la línea de 3"
    return None


def _own_fg(f: Facts) -> Optional[Tuple[str, str]]:
    (m2, a2), (m3, a3) = f["own"]["fg2"], f["own"]["fg3"]
    att = a2 + a3
    if att >= f["cfg"].summary_fg_min_att and (m2 + m3 + 0.5 * m3) / att <= f["cfg"].summary_fg_max_efg:
        return f"Tiro de campo: {m2 + m3}/{att}", "Mejorar la selección de tiro"
    return None


def _fouls(f: Facts) -> Optional[Tuple[str, str]]:
    return fouls_key(f)


def _cause(f: Facts) -> Optional[Tuple[str, str]]:
    return cause_key(f)


def _no_cause(f: Facts) -> Optional[Tuple[str, str]]:
    return cause_key(f, clear=False)


def _comeback(f: Facts) -> Optional[Tuple[str, str]]:
    """From the deepest point INSIDE the summarised window (where it started counts) to where it ended (issue #419)."""
    worst, now = f["worst_net"], f["net"]
    if -worst >= f["cfg"].summary_comeback_deficit and now - worst >= f["cfg"].summary_comeback_recovery:
        # told by OUR run (what went well), issue #516
        return f"Remontada {f['scope']}: de {worst:+d} a {now:+d} (parcial propio de {f['rise']:+d})", "Repetir lo que provocó el parcial propio: mantener lo que ha funcionado"
    return None


def _pace(f: Facts) -> Optional[Tuple[str, str]]:
    cfg = f["cfg"]
    return pace_key(f["pace"], f["own"]["pts"] - f["rival"]["pts"], cfg.summary_pace_delta, cfg.summary_pace_min_net)


_PERIOD_NAMES = {1: "1.er cuarto", 2: "2.º cuarto", 3: "3.er cuarto", 4: "4.º cuarto"}


def _moment(at: int, start: int) -> Tuple[str, str]:
    """``(period name, clock)`` of a second of a window that begins in ``start``, e.g. ``("2.º cuarto", "4:36")``. A basket at the buzzer is of the quarter that ends (#1442)."""
    period, remaining = period_and_remaining(at, closing=at > start)
    return _PERIOD_NAMES.get(period, "prórroga"), f"{remaining // 60}:{remaining % 60:02d}"


def _origin(f: Facts) -> str:
    """Where a conceded run comes from (#565): the score difference it started from and reached, and between which moments."""
    (p_from, c_from), (p_to, c_to) = _moment(f["drop_from"], f["start"]), _moment(f["drop_to"], f["start"])
    when = f"en el {p_from} del {c_from} al {c_to}" if p_from == p_to else f"del {p_from} {c_from} al {p_to} {c_to}"
    return f"de {f['drop_net']:+d} a {f['drop_net'] - f['drop']:+d}, {when}"


def _conceded_run_text(f: Facts) -> str:
    """The biggest fall of the window. When the window closed above where the fall ended it says where it closed (#1348: «Parcial en contra: -12» in a quarter that closed -10 was read as
    the result of the quarter). A fall that starts from a tie is a deficit, not a run: «Llegó a ir -12 (...) y acabó en -10»; one that starts from a lead is still a run, with the close added."""
    low, final = f["drop_net"] - f["drop"], f["own"]["pts"] - f["rival"]["pts"]
    if final <= low:
        return f"Parcial en contra: {-f['drop']:+d} ({_origin(f)})"
    if f["drop_net"] <= 0:
        return f"Llegó a ir {low:+d} ({_origin(f)}) y acabó en {final:+d}"
    return f"Parcial en contra: {-f['drop']:+d} ({_origin(f)}); acabó en {final:+d}"


def _collapse(f: Facts) -> Optional[Tuple[str, str]]:
    if f["drop"] >= f["cfg"].summary_collapse_drop:
        if f["drop_to"] == f["rise_from"] and _comeback(f) is not None:
            return None         # the fall that started the comeback is already in it (issue #516): the key is our run, not the rival's
        return _conceded_run_text(f), "Parar el parcial antes: tiempo muerto o cambio de defensa"
    return None


def _period_net(f: Facts) -> Optional[Tuple[str, str]]:
    net = f["own"]["pts"] - f["rival"]["pts"]
    if net >= f["cfg"].summary_period_net:
        return f"Parcial del cuarto: {net:+d}", "Mantener lo que ha funcionado"
    return None


_CANDIDATES: List[Tuple[str, _Candidate]] = [
    ("comeback", _comeback), ("collapse", _collapse), ("cause", _cause), ("pace", _pace), ("turnovers", _turnovers), ("rival_orb", _rival_orb), ("rival_scorer", _rival_scorer), ("own_ft", _own_ft),
    ("own_threes", _own_threes), ("rival_threes", _rival_threes), ("own_fg", _own_fg), ("fouls", _fouls),
    ("no_cause", _no_cause), ("period_net", _period_net),
]


def _net_changes(log: List[Any], own: str, rival: str) -> List[Tuple[int, int]]:
    """``(second, change of the net score (own - rival))`` of every basket."""
    return [(e[0], e[3] if e[1] == own else -e[3]) for e in log if e[2] == "pts" and e[1] in (own, rival)]


def _net_range(before: List[Tuple[int, int]], changes: List[Tuple[int, int]]) -> Tuple[int, int]:
    """(worst, final) net points of the window: the deepest the net went, the start counting, and where it ended.
    What happened ``before`` only gives the net the window starts from (issue #419: a quarter is measured on its own)."""
    net = sum(change for _, change in before)
    worst = net
    for _, change in changes:
        net += change
        worst = min(worst, net)
    return worst, net


def _net_drop(changes: List[Tuple[int, int]], start: int) -> Tuple[int, int, int, int]:
    """The biggest fall of the net score from its best point within the window: a hard run conceded.
    ``(drop, low_at, high_at, high_net)``: its size, the moment it ended, the moment it started and the net it started from."""
    net = best = drop = 0
    low_at = high_at = high_net = start
    best_at = start
    for at, change in changes:
        net += change
        if net > best:
            best, best_at = net, at
        if best - net > drop:
            drop, low_at, high_at, high_net = best - net, at, best_at, best
    return drop, low_at, high_at, high_net


def _net_rise(changes: List[Tuple[int, int]], start: int) -> Tuple[int, int]:
    """The biggest rise of the net score from a low point to a later one within the window (our best run), and the moment it started (issue #516)."""
    net = low = rise = 0
    low_at = rise_from = start
    for at, change in changes:
        net += change
        if net < low:
            low, low_at = net, at
        if net - low > rise:
            rise, rise_from = net - low, low_at
    return rise, rise_from


def _foul_trouble(snap: Dict[str, Any], ctx: RuleContext, periods: List[int]) -> List[Dict[str, Any]]:
    """The own players with fouls at the END of the window: the count of the snapshot minus the fouls of the periods after its last one (the feed's own count stays).
    The post-match report holds the snapshot of the end of the game, and live can already hold the first seconds of the next period (#1212)."""
    last = max(periods)
    found = [{"name": p["name"].strip(), "pf": p["pf"] - sum(n for k, n in (p.get("pf_by_period") or {}).items() if int(k) > last)}
             for p in snap["players"].values() if p["team_id"] == ctx.own_team_id]
    return [t for t in found if t["pf"] >= ctx.config.summary_foul_trouble_pf]


def _facts(snap: Dict[str, Any], ctx: RuleContext, periods: List[int]) -> Facts:
    """What the summary of one period, or of the first half, knows. Everything is measured inside it, except the pace, which is also
    compared with the game before it."""
    first, last, game = periods[0], periods[-1], snap.get("log", [])
    start, end = period_start(first), period_start(last) + period_length(last)
    log, rival = of_periods(game, first, last), ctx.rival_team_id or ""
    scorers = [(player_points(log, pid, start, end), p["name"].strip()) for pid, p in snap["players"].items()
               if p["team_id"] == rival]
    pts, name = max(scorers, default=(0, ""))
    own_fouls = ((snap["teams"].get(ctx.own_team_id) or {}).get("fouls_by_period") or {})
    rival_fouls = ((snap["teams"].get(rival) or {}).get("fouls_by_period") or {})
    changes = _net_changes(log, ctx.own_team_id, rival)
    worst, net = _net_range(_net_changes(of_periods(game, 1, first - 1), ctx.own_team_id, rival), changes)
    drop, drop_to, drop_from, drop_net = _net_drop(changes, start)
    rise, rise_from = _net_rise(changes, start)
    return {"cfg": ctx.config, "basic": is_basic(snap, ctx.basic_season), "start": start, "own": window_stats(log, ctx.own_team_id, start, end), "rival": window_stats(log, rival, start, end),
            "scorer": (name, pts), "fouls": sum(own_fouls.get(str(p), 0) for p in periods), "worst_net": worst, "net": net,
            "rival_fouls": sum(rival_fouls.get(str(p), 0) for p in periods), "window_s": end - start, "baselines": ctx.team_baselines,
            "trouble": _foul_trouble(snap, ctx, periods),
            "drop": drop, "drop_to": drop_to, "drop_from": drop_from, "drop_net": drop_net, "rise": rise, "rise_from": rise_from, "scope": "en la 1.ª parte" if len(periods) > 1 else "en el cuarto",
            "pace": pace_facts(game, ctx.own_team_id, rival, first, last, ctx.team_baselines)}


def _period_to_sum_up(snap: Dict[str, Any], grace_s: int) -> Optional[int]:
    """The period whose summary is due: the one that has just ended (clock at 0:00) or, if the poll missed that instant, the
    previous one while the next period is still in its first ``grace_s`` seconds. The key makes sure it is said once."""
    period, remaining = snap["period"], snap["remaining"]
    if remaining == 0 and period in _TITLES:
        return period
    if period - 1 in _TITLES and period_length(period) - remaining <= grace_s:
        return period - 1
    return None


def period_keys(snap: Dict[str, Any], ctx: RuleContext, period: int) -> Tuple[List[str], List[str]]:
    """The keys and the adjustments of ONE period as the summary of the quarter would say them (used by the post-match report)."""
    facts = _facts(snap, ctx, [period])
    found = [hit for _, test in _CANDIDATES if (hit := test(facts)) is not None][:MAX_KEYS]
    return [text for text, _ in found], list(dict.fromkeys(adjustment for _, adjustment in found))[:MAX_ADJUSTMENTS]


def _points_of(snap: Dict[str, Any], ctx: RuleContext, first: int, last: int) -> Tuple[int, int]:
    """``(own, rival)`` points of the periods ``first`` to ``last``, by the log."""
    log = of_periods(snap.get("log", []), first, last)
    own, rival = (sum(e[3] for e in log if e[2] == "pts" and e[1] == team) for team in (ctx.own_team_id, ctx.rival_team_id or ""))
    return own, rival


def summary_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    period = _period_to_sum_up(snap, ctx.config.summary_grace_s)
    if period is None:
        return []
    end = period_start(period) + period_length(period)
    facts = _facts(snap, ctx, [1, 2] if period == 2 else [period])               # halftime sums up the whole first half
    found = [(key, hit) for key, test in _CANDIDATES if (hit := test(facts)) is not None][:MAX_KEYS]
    adjustments = list(dict.fromkeys(adjustment for _, (_, adjustment) in found))[:MAX_ADJUSTMENTS]
    own, rival = facts["own"]["pts"], facts["rival"]["pts"]
    rival_id = ctx.rival_team_id or ""
    log_score = _points_of(snap, ctx, 1, period)                                                                     # the game, up to the end of the period, by the log
    # what the staff sees on the scoreboard wins over the log when both are at the end of the period: a correction of the table can leave the log with other points (#560)
    header = header_score(snap, ctx.own_team_id, rival_id, period)
    score = header or log_score
    if header and period <= 2:
        own, rival = score                                                                                           # the first quarter and the first half start at 0-0
    quarter = score if header and period == 1 else _points_of(snap, ctx, period, period)
    own_id = ctx.own_team_id
    message = f"{_TITLES[period]}: {_points('marcador', snap, own_id, score)}; " + (
        f"1.ª parte {score_text(snap, own_id, own, rival)}; 2.º cuarto {score_text(snap, own_id, quarter[0], quarter[1])}."
        if period == 2 else f"{_points(f'{_ORDINALS[period]} cuarto', snap, own_id, quarter)}.") + " "
    message += "Claves: " + "; ".join(text for _, (text, _) in found) + "." if found else "Sin claves destacadas."
    if facts["pace"]:
        message += " " + pace_line(facts["pace"])
    return [Advice(
        key=f"summary:{period}", id="period_summary", severity="info", category="resumen", message=message,
        evidence={"period": period, "own_points": own, "rival_points": rival, "keys": [key for key, _ in found],
                  "adjustments": adjustments, "pace": facts["pace"], "score": {"own": score[0], "rival": score[1]},
                  **({"log_score": {"own": log_score[0], "rival": log_score[1]}} if header and header != log_score else {}),
                  "period_points": {"own": quarter[0], "rival": quarter[1]}, **({"half_points": {"own": own, "rival": rival}} if period == 2 else {}),
                  "foul_trouble": facts["trouble"]},
        proposal=[tactic_proposal(a) for a in adjustments])]


def _edge_nets(snap: Dict[str, Any], ctx: RuleContext, through: int, kind: str) -> List[int]:
    """Net points (own - rival) of the first or last ``edge_window_s`` of each quarter up to ``through``."""
    rival, width = ctx.rival_team_id or "", ctx.config.edge_window_s
    nets = []
    for p in range(1, through + 1):
        log = of_periods(snap.get("log", []), p)
        start, end = period_start(p), period_start(p) + period_length(p)
        lo, hi = (start, start + width) if kind == "start" else (end - width, end)
        nets.append(window_stats(log, ctx.own_team_id, lo, hi)["pts"] - window_stats(log, rival, lo, hi)["pts"])
    return nets


_EDGE_TEXT = {
    "start": ("Inicios de cuarto", "Preparar la salida del próximo cuarto: quinteto y primera jugada"),
    "end": ("Cierres de cuarto", "Cuidar los últimos 2:00 de cada cuarto: última posesión y no regalar faltas"),
}


def edges_rule(snap: Dict[str, Any], ctx: RuleContext) -> List[Advice]:
    period = _period_to_sum_up(snap, ctx.config.summary_grace_s)
    if period is None or not ctx.rival_team_id:
        return []
    cfg, out = ctx.config, []
    for kind, (label, advice) in _EDGE_TEXT.items():
        nets = _edge_nets(snap, ctx, period, kind)
        if len(nets) < cfg.edge_min_periods or sum(1 for n in nets if n < 0) < cfg.edge_min_periods or sum(nets) > -cfg.edge_net:
            continue
        out.append(Advice(
            key=f"edges:{kind}:{period}", id="period_edge_deficit", severity="info", category="resumen",
            message=f"{label}: {', '.join(f'{n:+d}' for n in nets)} ({sum(nets):+d} acumulado).",
            evidence={"kind": kind, "nets": nets, "total": sum(nets), "window_s": cfg.edge_window_s},
            proposal=[tactic_proposal(advice)]))
    return out
