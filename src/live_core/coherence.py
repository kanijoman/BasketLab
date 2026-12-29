"""The alerts do not contradict each other (feedback 0.4.0, #568): «subir el ritmo» and a minute later «bajar el ritmo»; «mantener el quinteto» and «sacar a la jugadora»; that a player rests
and that she comes back (#1449).

Some alerts take a STANCE on a topic of the game, or on more than one: ``stances_of`` reads them from the alert (a table, not code in every rule). The engine remembers the last stance said on
each topic (``Coherence``); a new alert with the OPPOSITE stance within ``conflict_window_s`` waits (it is not recorded as said, so it comes back if it still holds when the window is over)
unless it is more severe than the one it contradicts, and then it goes ahead telling that it changes what was said. Standard library only.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict, List, Optional, Tuple

from .advice_types import SEVERITY_RANK, Advice
from .clock import period_and_remaining

# kind of topic -> {direction: what it was, in the staff's words}
LABELS = {
    "pace": {"up": "subir el ritmo", "down": "bajar el ritmo"},
    "rotation": {"keep": "mantener el quinteto", "change": "cambiar jugadores"},
    "player": {"rest": "darle descanso", "play": "que volviera a pista"},          # a topic per player: ``player:<id>``
}
_OPPOSITE = {"up": "down", "down": "up", "keep": "change", "change": "keep", "rest": "play", "play": "rest"}

Stance = Tuple[str, str, str]          # (topic, direction, label)
_Read = Callable[[Advice], List[Tuple[str, str]]]


def _pace_control(a: Advice) -> List[Tuple[str, str]]:
    return [("pace", a.evidence["direction"])] if a.evidence.get("direction") in ("up", "down") else []


def _win_flip(a: Advice) -> List[Tuple[str, str]]:
    return [("pace", a.evidence["lever_direction"])] if a.evidence.get("lever") == "pace" and a.evidence.get("lever_direction") in ("up", "down") else []


def _player(way: str) -> _Read:
    """A change of players that is about one of them: whether she rests or plays."""
    return lambda a: [("rotation", "change"), (f"player:{a.evidence['player_id']}", way)]


_STANCES: Dict[str, _Read] = {
    "pace_control": _pace_control,
    "win_flip": _win_flip,
    "own_run": lambda a: [("rotation", "keep")],
    "timeout_followup": lambda a: [("rotation", "keep")] if a.evidence.get("worked") is True else [],
    "fatigue_high": _player("rest"),
    "own_key_bench": _player("play"),
    "lineup_net": lambda a: [("rotation", "change")],
    "player_plus_minus": _player("rest"),
}


def stances_of(advice: Advice) -> List[Stance]:
    """``(topic, direction, label)`` of each stance the alert takes; most of them take none."""
    read = _STANCES.get(advice.id)
    return [(topic, way, LABELS[topic.split(":")[0]][way]) for topic, way in (read(advice) if read else [])]


def _when(at: int) -> str:
    period, remaining = period_and_remaining(at)
    return f"{'prórroga' if period > 4 else f'{period}.º cuarto'} {remaining // 60}:{remaining % 60:02d}"


class Coherence:
    """The memory of the engine: the last stance said on each topic."""

    def __init__(self) -> None:
        self._said: Dict[str, Dict[str, Any]] = {}

    def check(self, advice: Advice, now: int, window_s: int) -> Optional[Advice]:
        """The alert to say (with a note when it changes what was said), or None when it must wait. Nothing is recorded: ``said`` does that once it is emitted."""
        against = [before for topic, way, _ in stances_of(advice) for before in [self._said.get(topic)]
                   if before and before["direction"] == _OPPOSITE[way] and now - before["at"] < window_s]
        if not against:
            return advice
        if any(SEVERITY_RANK[advice.severity] >= SEVERITY_RANK[before["severity"]] for before in against):
            return None
        last = max(against, key=lambda before: before["at"])          # one note is enough: the last thing said
        return dataclasses.replace(advice, message=f"{advice.message} Cambia lo dicho antes ({_when(last['at'])}): entonces se aconsejó {last['label']}.")

    def said(self, advice: Advice, now: int) -> None:
        for topic, way, label in stances_of(advice):
            self._said[topic] = {"direction": way, "label": label, "at": now, "severity": advice.severity}
