"""The periods of a game (#1131): the canonical documents of the external sources say them in ``HEADER.PERIODS`` (NCAA men play two halves of 20 minutes); FEB has none and plays four quarters
of ten. A FBCYL game says its own in ``stats.periodDurationList`` (minibasket plays periods of 6, #1185)."""
from __future__ import annotations

from typing import Any, Dict

from src.live_core.clock import FEB_SCHEME, Scheme


def _fbcyl_scheme(game_doc: Dict[str, Any]) -> Scheme:
    """Four periods of the same length listed by ``stats.periodDurationList``; anything else (no list, an incomplete one, periods of different length) is the usual four of ten."""
    listed = ((game_doc.get("stats") or {}).get("periodDurationList") or [])[:4]
    ok = len(listed) == 4 and all(isinstance(m, (int, float)) and not isinstance(m, bool) and m > 0 and float(m).is_integer() for m in listed) and len(set(listed)) == 1
    return Scheme(4, int(listed[0])) if ok else FEB_SCHEME


def scheme_of(game_doc: Dict[str, Any]) -> Scheme:
    """The regulation of the game of ``game_doc``: ``HEADER.PERIODS`` (``{"regulation": n, "minutes": m}``) when it says one, ``stats.periodDurationList`` for FBCYL, else four quarters of ten."""
    if "moves" in game_doc and "HEADER" not in game_doc:
        return _fbcyl_scheme(game_doc)
    periods = (game_doc.get("HEADER") or {}).get("PERIODS")
    if isinstance(periods, dict):
        try:
            regulation, minutes = int(periods["regulation"]), int(periods["minutes"])
        except (KeyError, TypeError, ValueError):
            return FEB_SCHEME
        if regulation > 0 and minutes > 0:
            return Scheme(regulation, minutes)
    return FEB_SCHEME
