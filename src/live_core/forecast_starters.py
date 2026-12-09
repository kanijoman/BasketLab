"""Forecast of the starting five when the feed does not write it (issue #1299).

FBCYL and some FEB matches (Universidad de León - Babieca) write no "enters the court" lines at the tip-off, so the engine only puts a player on court at her first action. The
package knows who usually starts (``starts`` of every player's baseline, from ``tip_off_starters`` over the season): while a team has made no substitution in the 1st period,
the players missing from its five are filled in with the ones that start most often, and marked ``forecast`` (a fact is never marked). Nothing else changes: the engine's own
state, minutes and lineups are the facts; this is only what the snapshot SHOWS, and what the rules that read who is on court see, until a substitution makes it unknowable.
"""
from typing import Any, Dict

FIVE = 5


def _no_exit_yet(players: Dict[str, Dict[str, Any]], team_id: str) -> bool:
    return all(not p.get("stints_done") for p in players.values() if p["team_id"] == team_id)


def forecast_starters(snapshot: Dict[str, Any], baselines: Dict[str, Dict[str, Any]]) -> None:
    """Fills in, in place, the on-court flag of the usual starters of each team that has fewer than five on court. ``baselines``: the players of both teams (the package's tables)."""
    if snapshot.get("period") != 1:
        return
    players = snapshot.get("players") or {}
    for team_id in {str(p["team_id"]) for p in players.values() if p.get("team_id") is not None}:
        mine = {pid: p for pid, p in players.items() if str(p["team_id"]) == team_id}
        missing = FIVE - sum(1 for p in mine.values() if p["on_court"])
        if missing <= 0 or not _no_exit_yet(mine, team_id):
            continue
        usual = sorted(((pid, b) for pid, b in baselines.items() if pid in mine and not mine[pid]["on_court"] and (b.get("starts") or 0) > 0),
                       key=lambda item: (-item[1]["starts"], -(item[1].get("avg_min") or 0), item[0]))
        for pid, _ in usual[:missing]:
            mine[pid]["on_court"] = True
            mine[pid]["forecast"] = True
