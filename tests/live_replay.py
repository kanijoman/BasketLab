"""When to ask a recording what the app would have seen (#1149): the document only changes at a recorded frame, and a poll that fell in a gap (FEB answered nothing) is retried later, so the first state served after each gap is a step too."""
from __future__ import annotations

from typing import Any, List


def replay_times(feed: Any) -> List[float]:
    """The frames of ``feed`` and the end of each of its gaps, in order."""
    ends = [float(end) for spans in (feed._data.get("gaps") or {}).values() for _start, end in spans]
    return sorted({float(f["t"]) for f in feed.frames} | set(ends))
