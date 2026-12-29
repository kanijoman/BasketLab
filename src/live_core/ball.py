"""Who has the ball now and the free throws that are waiting, from the events as they come (issues #497 and #1446).

For the scoreboard of the app and the last minutes of the win probability. It is an indicator: the exact possessions of ``possessions.py`` are only known once each one is closed.

* A basket and a turnover give the ball to the rival, a miss to nobody until the rebound, a rebound or a steal to who makes it, and a foul without free throws to who suffers it.
* A foul says how many free throws it brings (``Event.free_throws``). While they wait the ball is the shooter's. After the last one it is the rival's if it goes in and nobody's if not; the shooter's
  again after a foul that also gives the ball (FIBA 37 and 38: in the archive that team plays next in 98 to 100 % of them) and, after a technical, of who had it. The disqualifying foul with ONE free
  throw is the technical that sends the coach off. The free throws of a technical may be written after the others: whose ball it is they do not say.
* A line that does not say how many (every foul of Primera Nacional Femenina) brings two, one after a basket of the shooter, and one more is only that: the third of a three-point shot (in the
  archive the rival plays next in 23 of 24). It is a guess, so any play ends it, and so does the other team on the line.
* Free throws come with the clock stopped: when the line says how many, a play of the same second is one more line of that stoppage (the turnover FEB added to the unsportsmanlike fouls of 2025-26)
  and a later one means that nobody wrote them.

Standard library only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from .events import Event

_TECHNICAL = ("technical", "technical_2")
_GIVES_THE_BALL = ("unsportsmanlike", "flagrant", "disruptive", "disqualifying")
_PLAYS = ("fg2", "fg3", "turnover", "rebound", "steal")


class BallTracker:
    def __init__(self, team_ids: Sequence[str]) -> None:
        ids = list(team_ids)
        self._other: Dict[Optional[str], str] = {ids[0]: ids[1], ids[1]: ids[0]} if len(ids) == 2 else {}
        self._clear(1)

    def _clear(self, period: int) -> None:
        self._period = period
        self._has: Optional[str] = None
        self._since, self._why = 0, ""                 # no reason yet: nothing to say
        self._basket: List[Any] = []                   # the last field goal, [team, second]: what makes a free throw an and-one
        self._thrown: List[Any] = []                   # and the last free throw, for the ones nobody announced
        self._no_trip()

    def _no_trip(self) -> None:
        self._waiting: Dict[str, int] = {}             # free throws to come, by team
        self._trip_at = 0
        self._then: Optional[str] = None               # who has the ball after them
        self._loose = False                            # and whether a miss of the last one is a ball for whoever takes it
        self._guess = False                            # whether how many there are is only what is usual

    def snapshot(self) -> Optional[Dict[str, Any]]:
        """``{team_id, since, why}``, with ``free_throws`` (team -> how many) and ``then`` while they wait; None when there is nothing to say."""
        if not self._why:
            return None
        trip = {"free_throws": dict(self._waiting), "then": self._then} if self._waiting else {}
        return {"team_id": self._has, "since": self._since, "why": self._why, **trip}

    def feed(self, ev: Event) -> None:
        if not self._other:
            return
        if ev.kind in ("period_start", "period_end") or ev.period != self._period:
            self._clear(ev.period)
        if ev.team_id not in self._other or ev.elapsed < self._since:      # a line that comes late says nothing of now
            return
        if ev.kind == "foul":
            self._foul(ev)
        elif ev.kind == "ft":
            self._free_throw(ev)
        elif ev.kind in _PLAYS:
            self._play(ev)

    def _give(self, team: Optional[str], ev: Event, why: str) -> None:
        self._has, self._since, self._why = team, ev.elapsed, why

    def _play(self, ev: Event) -> None:
        if ev.made:
            self._basket = [ev.team_id, ev.elapsed]
        if self._waiting and not self._guess and ev.elapsed <= self._trip_at:
            return
        self._no_trip()
        if ev.kind in ("fg2", "fg3"):
            self._after_shot(ev)
        elif ev.kind == "turnover":
            self._give(self._other[ev.team_id], ev, "turnover")
        else:
            self._give(ev.team_id, ev, ev.kind)

    def _after_shot(self, ev: Event) -> None:
        self._give(self._other[ev.team_id] if ev.made else None, ev, "made_basket" if ev.made else "miss")

    def _foul(self, ev: Event) -> None:
        shooter, count, kind = self._other[ev.team_id], ev.free_throws, ev.foul_type
        if count is None or kind == "disqualified":
            return
        technical = kind in _TECHNICAL or kind == "disqualifying" and count == 1
        if count == 0:
            if not technical and not self._waiting:
                self._give(shooter, ev, "foul")
            return
        if not technical:
            keeps = kind in _GIVES_THE_BALL
            self._then, self._loose = shooter if keeps else ev.team_id, not keeps
        elif not self._waiting:
            self._then, self._loose = self._has, False
        if not self._waiting:                          # otherwise it is of the team that was already on the line
            self._guess = False
            self._give(shooter, ev, "foul")
        self._wait(shooter, count, ev)

    def _wait(self, shooter: str, count: int, ev: Event) -> None:
        self._waiting[shooter] = self._waiting.get(shooter, 0) + count
        self._trip_at = ev.elapsed

    def _free_throw(self, ev: Event) -> None:
        team, now = ev.team_id, [ev.team_id, ev.elapsed]
        if team not in self._waiting:                  # nobody said how many
            if self._guess or not self._waiting:
                self._no_trip()
                self._then, self._loose, self._guess = self._other[team], True, True
            self._wait(team, 1 if now in (self._basket, self._thrown) else 2, ev)
        self._trip_at, self._thrown = max(self._trip_at, ev.elapsed), now
        self._waiting[team] -= 1
        if not self._waiting[team]:
            del self._waiting[team]
        last_loose = self._loose and team not in self._waiting and team == self._other[self._then]
        if last_loose:                                 # settled here: the ones of a technical that are left do not change it
            self._then, self._loose = self._then if ev.made else None, False
        if self._waiting:
            self._give(team if team in self._waiting else next(iter(self._waiting)), ev, "free_throw")
        elif last_loose:
            self._after_shot(ev)
        else:
            self._give(self._then, ev, "free_throw")
