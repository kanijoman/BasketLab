"""Statistics over a window of the event log, and the diagnosis of a run or a drought.

Reads the log entries ``[elapsed, team_id, kind, value, player_id, period]`` of ``state.LiveGame`` (kinds: pts, fg2, fg3,
ft, tov, orb, stl, timeout). Entries without a player or a period (4 or 5 elements) still count.
Standard library only. Rules (runs, droughts, shooting streaks, hot players) build on these helpers.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .clock import clock_text, period_and_remaining, period_start
from .config import RuleConfig

_SHOT_KINDS = ("fg2", "fg3", "ft")
_FIELD_GOALS = ("fg2", "fg3")


def player_name(p: Dict[str, Any]) -> str:
    """The name of a player of a snapshot, trimmed (the feed pads them)."""
    return p["name"].strip()


def names_of(snap: Dict[str, Any]) -> Dict[str, str]:
    """Player id -> name (trimmed) of a snapshot: what the alerts say instead of an id."""
    return {pid: player_name(p) for pid, p in snap.get("players", {}).items()}


def player_of(entry: Sequence[Any]) -> Optional[str]:
    return entry[4] if len(entry) > 4 else None


def period_of(entry: Sequence[Any]) -> int:
    """The period of an entry; one that does not say it, by its second (the one a period ends is still of that period)."""
    return entry[5] if len(entry) > 5 else period_and_remaining(entry[0], closing=True)[0]


def of_periods(log: Iterable[Sequence[Any]], first: int, last: Optional[int] = None) -> List[Sequence[Any]]:
    """The entries of the periods ``first`` to ``last`` (only ``first`` without it). A window that starts or ends with a period needs it: the windows include both ends, and the second a period ends is
    the one the next one starts, so a basket at the buzzer was in the two (#1442)."""
    return [e for e in log if first <= period_of(e) <= (first if last is None else last)]


def quarter_log(snap: Dict[str, Any]) -> List[Sequence[Any]]:
    """The entries of the period in play: what a window cut by ``run_start`` reads."""
    return of_periods(snap.get("log", []), snap.get("period", 1))


def run_start(snap: Dict[str, Any], length: int) -> int:
    """Where the window of a run of ``length`` seconds starts: a run does not cross the change of quarter (issue #515: «parcial 1-9» 30 s into a quarter was a 1-7 of the previous one).
    The turnover alerts and the flow windows use it too (feedback of the 0.5.2: «5 pérdidas en los últimos 5 min» 1:40 into a quarter counted three of the previous one)."""
    return max(snap["elapsed"] - length, period_start(snap.get("period", 1)))


def recent_text(snap: Dict[str, Any], length: int, detail: str = "") -> str:
    """What a window of ``length`` seconds cut by ``run_start`` covered, in words: «en los últimos 5 min», «en los últimos 2:30», or «en lo que va de cuarto (1:40)» when the period is younger.
    A ``detail`` goes in the same parentheses: «en los últimos 5 min (3 pérdidas)», «en lo que va de cuarto (1:40; 3 pérdidas)»."""
    now, period = snap["elapsed"], snap.get("period", 1)
    span = now - run_start(snap, length)
    if span >= length:
        text, notes = "en los últimos " + (clock_text(length) if length % 60 else f"{length // 60} min"), [detail]
    else:
        text, notes = f"en lo que va de {'prórroga' if period > 4 else 'cuarto'}", [clock_text(span), detail]
    inside = "; ".join(note for note in notes if note)
    return f"{text} ({inside})" if inside else text


def window_stats(log: Iterable[Sequence[Any]], team_id: str, start: int, end: int) -> Dict[str, Any]:
    """What ``team_id`` did in the game-seconds ``[start, end]`` (both ends included)."""
    s: Dict[str, Any] = {"pts": 0, "fg2": [0, 0], "fg3": [0, 0], "ft": [0, 0], "tov": 0, "tov_by_player": {},
                         "orb": 0, "stl": 0, "timeouts": 0}
    for e in log:
        if e[1] != team_id or not start <= e[0] <= end:
            continue
        kind = e[2]
        if kind == "pts":
            s["pts"] += e[3]
        elif kind in _SHOT_KINDS:
            s[kind][1] += 1
            s[kind][0] += 1 if e[3] else 0
        elif kind == "tov":
            s["tov"] += 1
            if player_of(e):
                s["tov_by_player"][player_of(e)] = s["tov_by_player"].get(player_of(e), 0) + 1
        elif kind == "orb":
            s["orb"] += 1
        elif kind == "stl":
            s["stl"] += 1
        elif kind == "timeout":
            s["timeouts"] += 1
    return s


def _gap(log: Iterable[Sequence[Any]], team_id: str, now: int, since: int, kinds: Sequence[str], made_only: bool) -> int:
    last = since
    for e in log:
        if e[1] == team_id and e[0] <= now and e[2] in kinds and (e[3] if made_only else True):
            last = max(last, e[0])
    return max(0, now - last)


def scoring_gap(log: Iterable[Sequence[Any]], team_id: str, now: int, since: int = 0) -> int:
    """Game-seconds since ``team_id`` last scored (free throws count); since ``since`` if it has not scored yet."""
    return _gap(log, team_id, now, since, ("pts",), made_only=False)


def field_goal_gap(log: Iterable[Sequence[Any]], team_id: str, now: int, since: int = 0) -> int:
    """Game-seconds since the last MADE field goal (free throws do not count)."""
    return _gap(log, team_id, now, since, _FIELD_GOALS, made_only=True)


def unanswered_run(log: Iterable[Sequence[Any]], team_id: str, now: int, first: int, length: int) -> Tuple[int, int]:
    """The run against ``team_id`` that is still on at ``now`` in the period that starts at ``first`` (#1450): ``(since, start)``. ``since`` is the second of its last point (``first`` without any), which
    identifies the run; the points of the other team count from ``start``: after that point, and only those of the last ``length`` seconds."""
    scored = [e[0] for e in log if e[1] == team_id and e[2] == "pts" and first <= e[0] <= now]
    since = max(scored, default=first)
    return since, max(since + 1 if scored else first, now - length)


def last_shots(log: Iterable[Sequence[Any]], team_id: str, n: int, kinds: Sequence[str] = _FIELD_GOALS,
               player_id: Optional[str] = None) -> List[int]:
    """Results (1 made, 0 missed) of the last ``n`` attempts of ``kinds``, oldest first; of one player if given."""
    shots = [int(bool(e[3])) for e in log
             if e[1] == team_id and e[2] in kinds and (player_id is None or player_of(e) == player_id)]
    return shots[-n:] if n > 0 else []


def trailing_makes(results: Sequence[int]) -> int:
    """Consecutive makes at the end of a list of shot results."""
    count = 0
    for r in reversed(results):
        if not r:
            break
        count += 1
    return count


def points_after_turnovers(log: Iterable[Sequence[Any]], team_id: str, rival_id: str, start: int, end: int,
                           horizon: int) -> int:
    """Points ``rival_id`` scored within ``horizon`` game-seconds after a turnover of ``team_id`` (turnovers in ``[start, end]``).

    Each rival basket counts once, however many turnovers it follows.
    """
    entries = list(log)
    times = [e[0] for e in entries if e[1] == team_id and e[2] == "tov" and start <= e[0] <= end]
    return sum(e[3] for e in entries if e[1] == rival_id and e[2] == "pts" and any(t <= e[0] <= t + horizon for t in times))


def scores_after_timeouts(log: Iterable[Sequence[Any]], team_id: str, window_s: int, now: int) -> Tuple[int, int]:
    """``(timeouts, followed)`` of a team: its timeouts whose ``window_s`` seconds are over (or already answered), and how many of
    them were followed by a basket of the same team inside the window (issue #249). A timeout still inside its window and not yet
    followed by a basket counts for neither."""
    entries = list(log)
    timeouts = [e[0] for e in entries if e[1] == team_id and e[2] == "timeout" and e[0] <= now]
    scores = [e[0] for e in entries if e[1] == team_id and e[2] == "pts"]
    counted = followed = 0
    for t in timeouts:
        scored = any(t <= s <= t + window_s for s in scores)
        if scored or now >= t + window_s:
            counted += 1
            followed += 1 if scored else 0
    return counted, followed


def player_form(log: Iterable[Sequence[Any]], team_id: str, player_id: str, now: int, window_s: int, since: int = 0) -> Dict[str, int]:
    """How a player is doing in the last ``window_s`` seconds, not before ``since`` (the start of the quarter in play: a streak does not cross the change of
    quarter, 0.4.2): ``pts`` and ``made_in_row`` (field goals made in a row at the end of his attempts of the window; a miss breaks the row)."""
    start, pts, shots = max(now - window_s, since), 0, []
    for e in log:
        if e[1] != team_id or player_of(e) != player_id or not start <= e[0] <= now:
            continue
        if e[2] == "pts":
            pts += e[3]
        elif e[2] in _FIELD_GOALS:
            shots.append(int(bool(e[3])))
    return {"pts": pts, "made_in_row": trailing_makes(shots)}


def player_points(log: Iterable[Sequence[Any]], player_id: str, start: int, end: int) -> int:
    return sum(e[3] for e in log if e[2] == "pts" and player_of(e) == player_id and start <= e[0] <= end)


# -- diagnosis ---------------------------------------------------------------------

# Heuristic points each event explains. Not calibrated: they only rank the causes of a window.
_WEIGHT = {"turnovers": 1.0, "rival_orb": 1.0, "own_free_throws": 1.0, "rival_threes": 1.0,
           "rival_free_throws": 0.5, "own_cold": 0.5}
_COLD_FG_PCT = 0.30


def count_text(count: int, one: str, many: str) -> str:
    """``(1, "pérdida", "pérdidas")`` -> ``1 pérdida``; ``(3, ...)`` -> ``3 pérdidas``."""
    return f"{count} {one if count == 1 else many}"


def _turnover_text(own: Dict[str, Any], names: Dict[str, str]) -> str:
    text = count_text(own["tov"], "pérdida", "pérdidas")
    if own["tov_by_player"]:
        pid, k = max(sorted(own["tov_by_player"].items()), key=lambda kv: kv[1])
        if k >= 2:
            text += f" ({k} de {names.get(pid, pid)})"
    return text


def run_causes(own: Dict[str, Any], rival: Dict[str, Any], names: Dict[str, str], config: RuleConfig) -> List[Dict[str, Any]]:
    """Why a window went badly: ranked causes in Spanish, each ``{kind, count, points, text}``.

    ``own`` and ``rival`` are ``window_stats`` of the same window. A cause needs ``config.cause_min_count`` events;
    at most ``config.cause_max`` are returned, the ones that explain the most points first.
    """
    need = config.cause_min_count
    fga = own["fg2"][1] + own["fg3"][1]
    fgm = own["fg2"][0] + own["fg3"][0]
    ft_miss = own["ft"][1] - own["ft"][0]
    found = [
        ("turnovers", own["tov"], _turnover_text(own, names)),
        ("rival_orb", rival["orb"], count_text(rival["orb"], "rebote ofensivo del rival", "rebotes ofensivos del rival")),
        ("own_free_throws", ft_miss, count_text(ft_miss, "tiro libre fallado", "tiros libres fallados")),
        ("rival_threes", rival["fg3"][0], count_text(rival["fg3"][0], "triple del rival", "triples del rival")),
        ("rival_free_throws", rival["ft"][1], count_text(rival["ft"][1], "tiro libre del rival", "tiros libres del rival")),
    ]
    causes = [{"kind": k, "count": c, "points": round(c * _WEIGHT[k], 2), "text": t} for k, c, t in found if c >= need]
    if fga >= 2 * need and fgm / fga < _COLD_FG_PCT:
        causes.append({"kind": "own_cold", "count": fga - fgm, "points": round((fga - fgm) * _WEIGHT["own_cold"], 2),
                       "text": f"tiro propio {fgm}/{fga}"})
    causes.sort(key=lambda c: -c["points"])  # stable: ties keep the order above
    return causes[:config.cause_max]
