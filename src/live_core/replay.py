"""Replay support: cut a finished FEB game at a clock point so it looks like a live one.

Used by tests, model evaluation and the fake FEB server. The partial document carries a
roster-only box score (no stats), because the engine must not rely on final numbers.
"""

from __future__ import annotations

import copy
import time
from typing import Any, Callable, Dict, Iterable, Iterator, Optional

from .clock import elapsed_seconds, parse_clock
from .events import Event, parse_line

LIVE_STATUS = "2"
LIVE_STATUS_TEXT = "EN DIRECTO (REPLAY)"
_ROSTER_FIELDS = ("id", "no", "name", "logo", "captain")
_TEAM_FIELDS = ("id", "name", "logo", "teamCode", "clubCode")


def _clock_text(remaining: int) -> str:
    return f"{remaining // 60:02d}:{remaining % 60:02d}"


def running_score(events: Iterable[Optional[Event]]) -> Iterator[Dict[str, int]]:
    """Team id -> points after each line of a document, in its order: what the scoreboard said then. Of two lines with the same number the last one counts, as in the engine (#1121)."""
    seen: Dict[int, Event] = {}
    score: Dict[str, int] = {}
    for event in events:
        if event is not None:
            for line, sign in ((seen.get(event.num), -1), (event, 1)):
                if line is not None and line.points and line.team_id and not line.deleted:
                    score[line.team_id] = score.get(line.team_id, 0) + sign * line.points
            seen[event.num] = event
        yield dict(score)


def _cut_shotchart(feed: Any, cut: int) -> Any:
    """Shots up to the clock ("t" is time remaining); the final per-team stats are dropped."""
    if not isinstance(feed, dict) or not isinstance(feed.get("SHOTS"), list):
        return []
    kept = []
    for shot in feed["SHOTS"]:
        try:
            if elapsed_seconds(int(shot["quarter"]), parse_clock(shot["t"])) <= cut:
                kept.append(copy.deepcopy(shot))
        except (KeyError, TypeError, ValueError):
            continue
    return {"quarters": feed.get("quarters"), "duration": feed.get("duration"), "TEAM": [], "SHOTS": kept}


def roster_only_boxscore(doc: Dict[str, Any]) -> Dict[str, Any]:
    """The box score without statistics (a live feed has none worth trusting): teams and who is on the roster."""
    return {
        "TEAM": [
            {**{k: team[k] for k in _TEAM_FIELDS if k in team},
             "PLAYER": [{k: p[k] for k in _ROSTER_FIELDS if k in p} for p in team.get("PLAYER", [])]}
            for team in doc["BOXSCORE"]["TEAM"]
        ]
    }


def truncate_doc(doc: Dict[str, Any], period: int, remaining: int) -> Dict[str, Any]:
    """Return a deep copy of ``doc`` as it would look at ``period`` / ``remaining`` seconds left."""
    cut = elapsed_seconds(period, remaining)
    out = copy.deepcopy(doc)

    kept = []
    for line in out["PLAYBYPLAY"]["LINES"]:
        event = parse_line(line)
        if event is not None and event.elapsed <= cut:
            kept.append(line)
    out["PLAYBYPLAY"] = {**out["PLAYBYPLAY"], "LINES": kept}

    points = ([{}] + list(running_score(map(parse_line, kept))))[-1]

    header = out["HEADER"]
    header.update(status=LIVE_STATUS, statusText=LIVE_STATUS_TEXT, quarter=str(period),
                  time=_clock_text(remaining))
    for team in header.get("TEAM", []):
        team["pts"] = str(points.get(str(team["id"]), 0))

    out["BOXSCORE"] = roster_only_boxscore(doc)
    out["SHOTCHART"] = _cut_shotchart(doc.get("SHOTCHART"), cut)
    for key in ("SCOREBOARD", "TEAMSTATS", "TICKER", "OVERVIEW", "BANNER", "RANKING"):
        out.pop(key, None)
    return out


class ReplayClock:
    """Game time advancing at ``speed`` x real time from ``start_elapsed`` up to ``end_elapsed``."""

    def __init__(self, start_elapsed: int = 0, speed: float = 1.0, end_elapsed: Optional[int] = None,
                 time_fn: Callable[[], float] = time.monotonic) -> None:
        self._start, self._speed, self._end, self._time_fn = start_elapsed, speed, end_elapsed, time_fn
        self._t0 = time_fn()

    def seconds(self) -> float:
        """Like ``elapsed`` but with sub-second precision (recorded feeds have frames at fractions of a second)."""
        value = self._start + (self._time_fn() - self._t0) * self._speed
        return float(min(value, self._end) if self._end is not None else value)

    def elapsed(self) -> int:
        return int(self.seconds())

    def finished(self) -> bool:
        return self._end is not None and self.elapsed() >= self._end
