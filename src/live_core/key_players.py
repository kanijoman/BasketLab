"""Who a team leans on: its key players of today (issue #1449).

The WEIGHT of a player is the mean of her share of the minutes, the points and the valuation of her team in a usual game of hers. Today counts as ``TODAY_GAMES`` games of the season, and
everybody starts from ``PRIOR_GAMES`` of a reserve, who makes ``PRIOR_SHARE`` of the team: one good night or two games do not make a key player, and whoever left injured goes down.

Chosen on 2,809 close finishes of the archive, with only the games before each one: its first two make more of the points and of the valuation of the finish than the two with most minutes, and
come out the same all season; the numbers of the close finishes alone (usage, points, plus/minus) do not repeat (docs/evaluaciones/2026-12-29_jugadora-clave.md). A basic scoresheet
(``scoresheet.py``) has no rebounds, assists or steals: its valuation picks worse than the minutes and is left out. Standard library only.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from .boxscore import valuation
from .clock import GAME_SECONDS

PRIOR_GAMES, PRIOR_SHARE = 3, 0.10
TODAY_GAMES = 3
TEAM_SECONDS = 5 * GAME_SECONDS

Row = Dict[str, Any]


def _per_game(row: Row, per40: Optional[float]) -> Optional[float]:
    return None if per40 is None else per40 * row["avg_min"] / GAME_SECONDS


# a share: what she does in a usual game of the season (a row of the package, None if it does not say it) and what she has done today (a player of the snapshot)
_MINUTES = (lambda row: row["avg_min"], lambda p: p["minutes"])
_POINTS = (lambda row: _per_game(row, (row.get("impact40") or {}).get("pts")), lambda p: p["pts"])
_VALUATION = (lambda row: _per_game(row, row.get("val_per40")), valuation)


def _share(of: Tuple[Callable[[Row], Optional[float]], Callable[[Row], float]], season: Dict[str, Row], today: Dict[str, Row]) -> Optional[Dict[str, float]]:
    """player_id -> her part of the team, the season and today together; None if the package does not have it."""
    usual_of, now_of = of
    usual = {pid: usual_of(row) for pid, row in season.items()}
    if None in usual.values():
        return None
    team_games = sum(row["games"] * row["avg_min"] for row in season.values()) / TEAM_SECONDS
    team = sum(season[pid]["games"] * value for pid, value in usual.items()) / team_games
    now = {pid: now_of(p) for pid, p in today.items()}
    team_now = sum(now.values())
    if team <= 0:
        return None
    out = {}
    for pid in today:
        games = season[pid]["games"] if pid in season else 0
        today_share = now[pid] / team_now if team_now > 0 else PRIOR_SHARE
        out[pid] = (games * usual.get(pid, 0) / team + PRIOR_GAMES * PRIOR_SHARE + TODAY_GAMES * today_share) / (games + PRIOR_GAMES + TODAY_GAMES)
    return out


def weights(snap: Row, team_id: str, baselines: Dict[str, Row], basic: bool = False) -> Dict[str, float]:
    """player_id -> weight of the players of ``team_id`` who have played today (0.10 is a reserve; the first of a team has 0.17). Empty without the season of the team (``baselines``)."""
    season = {pid: row for pid, row in baselines.items() if row.get("games") and row.get("avg_min")}
    today = {pid: p for pid, p in snap["players"].items() if p["team_id"] == team_id and p["minutes"] > 0}
    if not season or not today:
        return {}
    shares = [share for share in (_share(of, season, today) for of in (_MINUTES, _POINTS, *(() if basic else (_VALUATION,)))) if share]
    return {pid: sum(share[pid] for share in shares) / len(shares) for pid in today}


def key_players(snap: Row, team_id: str, baselines: Dict[str, Row], n: int, basic: bool = False) -> List[str]:
    """The ``n`` players of ``team_id`` with most weight among those who have played today, the first one first."""
    found = weights(snap, team_id, baselines, basic)
    return sorted(found, key=lambda pid: (-found[pid], pid))[:n]
