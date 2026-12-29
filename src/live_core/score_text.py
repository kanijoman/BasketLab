"""How a score is written in the alerts (feedback 0.4.0, #560): like the scoreboard, the local team first.

The engine thinks from OUR side, but the staff reads the scoreboard: ``24-22`` there must be ``24-22`` in the notice, whoever we are. When the local team is the rival the
points of the rival go first and the difference says whose it is. Standard library only.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from .clock import period_length, period_start
from .windows import of_periods

# the scoreboard can be used for a period end only while it is still that end (a late poll has points of the next period that the log may not have yet)
HEADER_FRESH_S = 10


def own_first(snap: Dict[str, Any], own_id: str) -> bool:
    """Our points go first unless the snapshot says the local team is the other one (an old snapshot without ``home_id`` keeps our team first)."""
    home = snap.get("home_id")
    return home is None or home == own_id


def score_text(snap: Dict[str, Any], own_id: str, own_pts: int, rival_pts: int) -> str:
    """``24-22 (+2)``; with the rival as the local team ``22-24 (+2 para nosotros)``: the sign is always ours."""
    net = own_pts - rival_pts
    if own_first(snap, own_id):
        return f"{own_pts}-{rival_pts} ({net:+d})"
    return f"{rival_pts}-{own_pts} ({net:+d} para nosotros)"


def plain_score(snap: Dict[str, Any], own_id: str, own_pts: int, rival_pts: int) -> str:
    """``24-22`` in the order of the scoreboard, without the difference."""
    return f"{own_pts}-{rival_pts}" if own_first(snap, own_id) else f"{rival_pts}-{own_pts}"


def header_score(snap: Dict[str, Any], own_id: str, rival_id: str, period: int) -> Optional[Tuple[int, int]]:
    """``(own, rival)`` of the scoreboard (FEB's header) at the end of ``period``, when it can still say it: the snapshot is within ``HEADER_FRESH_S`` of that end. What the log
    already has of the next period is not of the one that ended (#1443)."""
    board, end = snap.get("scoreboard") or {}, period_start(period) + period_length(period)
    if own_id not in board or rival_id not in board or snap["elapsed"] - end > HEADER_FRESH_S:
        return None
    later = [e for e in of_periods(snap.get("log", []), period + 1, snap["period"]) if e[2] == "pts"]
    own, rival = (board[team] - sum(e[3] for e in later if e[1] == team) for team in (own_id, rival_id))
    return own, rival
