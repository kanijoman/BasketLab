"""What each lineup and each player ON and OFF the court did in a finished game, with the court model and the exact possessions of the live engine (#1215).

A finished game knows who started: ``tip_off_starters`` reads them as the rest of the pbp package does (FEB: ``inn`` of the box score; FBCYL, which has no flag, and a FEB box
without it: who first appears in the moves other than by entering, ``points_by_origin.fbcyl_starters``), and ``LiveGame(starters=...)`` has them on court from the tip-off.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable

from src.live_core.events import Event

from .points_by_origin import fbcyl_starters, starters


def tip_off_starters(game: Dict[str, Any], events: Iterable[Event], is_fbcyl: bool) -> Dict[str, str]:
    """Player id -> team id of the five of each team at the tip-off. ``events`` in any order (they are put in the game's: clock, then line)."""
    ordered = sorted(events, key=lambda e: (e.elapsed, e.num))
    by_moves = fbcyl_starters(e for e in ordered if not e.deleted)
    if is_fbcyl:
        return {str(pid): str(team) for team, players in by_moves.items() for pid in players}
    out: Dict[str, str] = {}
    for team in (game.get("BOXSCORE") or {}).get("TEAM") or []:
        team_id = str(team.get("id"))
        flagged = starters(team)
        for pid in flagged or by_moves.get(team_id, set()):          # a box without ``inn``: who the moves say
            out[str(pid)] = team_id
    return out
