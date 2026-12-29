"""The play-by-play is behind the scoreboard (feedback 0.4.0, #564; #1443): the rules of recent actions wait.

FEB serves the header (the score the staff sees on the court, ``snapshot["scoreboard"]``) before the play-by-play lines: it is a basket ahead in one of every fifty polls of the real recordings
(26 of 1,324, at most three in a row). In that gap the log lacks the last baskets: a streak of misses «is still there» although the make that broke it is already on the scoreboard, a run is longer
than it is. It is the same pattern as ``lineup_settle``: a rule that reads the last actions is held back while the log has fewer points than the header, and it speaks on the next poll if what it saw
still holds.
The summary of a quarter waits too, at 0:00 and in the first seconds of the next one, until the two say the same: its score comes from the scoreboard and its quarter from the log, and they have to
add up.

A difference that does not go away (a correction of the table can leave the log with other points for the rest of the game: 3 of 6,120 games) is not waited for: what the two have differed in all along
the last ``log_lag_max_s`` game seconds is the normal state, and only what is over it holds the rules. Standard library only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from .clock import period_start
from .score_text import HEADER_FRESH_S

# the rules whose message depends on the last actions of the log (windows of seconds or minutes, last N attempts)
RECENT_ACTION_RULES = frozenset({
    "rival_run", "turnover_streak", "cold_shooting", "rival_hot_shooting", "scoring_drought", "long_run", "game_flow_windows",
    "after_timeout_scoring", "timeout_review", "timeout_followup",
})
QUARTER_END_RULES = frozenset({"period_summary"})


def scoreboard_of(doc: Dict[str, Any]) -> Optional[Dict[str, int]]:
    """Team id -> points of FEB's header, the score on the court; None when it does not say those of every team, and at 0-0 (what a feed that does not write the score says all along)."""
    try:
        points = {str(team["id"]): int(str(team["pts"])) for team in (doc.get("HEADER") or {})["TEAM"]}
    except (KeyError, TypeError, ValueError):
        return None
    return points if any(points.values()) else None


def at_a_quarter_end(snapshot: Dict[str, Any]) -> bool:
    """Whether a difference between the two may change what is told of the quarter that ended: its last basket with the clock at 0:00 and, while the scoreboard still tells it
    (``HEADER_FRESH_S``), the first one of the next quarter. Not at its 10:00: nobody has played yet, so what is missing is a correction."""
    return snapshot["remaining"] == 0 or 0 < snapshot["elapsed"] - period_start(snapshot["period"]) <= HEADER_FRESH_S


def _log_points(log: Any, team: str) -> int:
    return sum(e[3] for e in log if e[1] == team and e[2] == "pts")


def _normal(differences: Sequence[int]) -> int:
    """What a difference has been all along: the closest to zero it has come (0 when it has come and gone)."""
    low, high = min(differences), max(differences)
    return low if low > 0 else high if high < 0 else 0


class ScoreLag:
    """How far the log is from the scoreboard, poll after poll (one engine follows one match)."""

    def __init__(self) -> None:
        self._seen: List[Tuple[int, int, int]] = []        # (game second, own, rival): the points the scoreboard has over the log at each poll

    def read(self, snapshot: Dict[str, Any], own: str, rival: str, max_wait_s: int) -> Tuple[bool, bool]:
        """``(behind, apart)`` after this poll: the log lacks points the scoreboard has; the two do not say the same (in either direction)."""
        board, log, now = snapshot.get("scoreboard") or {}, snapshot.get("log", []), snapshot["elapsed"]
        if own not in board or rival not in board:
            return False, False
        difference = (board[own] - _log_points(log, own), board[rival] - _log_points(log, rival))
        since = now - max_wait_s
        earlier = [seen for seen in self._seen if seen[0] <= since][-1:]                       # what it was when the window started
        self._seen = earlier + [seen for seen in self._seen if since < seen[0] <= now and seen != (now, *difference)] + [(now, *difference)]
        normal = tuple(_normal([seen[side] for seen in self._seen]) if earlier else 0 for side in (1, 2))
        over = [d - n for d, n in zip(difference, normal)]
        return any(o > 0 for o in over), any(over)
