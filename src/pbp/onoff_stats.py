"""What each lineup and each player ON and OFF the court did in a finished game, with the court model and the exact possessions of the live engine (#1215).

A finished game knows who started: ``tip_off_starters`` reads them as the rest of the pbp package does (FEB: ``inn`` of the box score; FBCYL, which has no flag, and a FEB box
without exactly five flagged, as an external source that flags only some: who first appears in the moves other than by entering, ``points_by_origin.fbcyl_starters``), and ``LiveGame(starters=...)`` has them on court from the tip-off.

``game_onoff`` replays the game once with that ``LiveGame``: what each event changes (the box of the engine, the score, the fouls) goes to the five each team has on court after
it and to every player, ON or OFF; the seconds before an event go to the fives on court before it; each possession of the tracker (``analyse_game``, what ``DERIVED`` stores)
goes to the fives on court at the event that ends it (convention approved 30/11/2026: a possession ended by a basket is not given to the five that comes in during the stoppage).
A team without exactly five on court (a lost substitution) credits no five: its share goes to ``gap``, as ``lineup_gap`` does live. Standard library only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations as subsets
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.live_core.events import Event
from src.live_core.four_factors import FT_POSSESSION_COST
from src.live_core.state import LiveGame

from .game_events import game_events
from .game_possessions import analyse_game, game_teams
from .points_by_origin import fbcyl_starters, starters

Key = Tuple[str, ...]
# the counters of a bucket: the team's and, prefixed ``opp_``, the rival's (the names the IN/OUT and the lineups publish), from the box of the engine
_BOX = {"fgm_2": ("fg2m",), "fga_2": ("fg2a",), "fgm_3": ("fg3m",), "fga_3": ("fg3a",), "ftm": ("ftm",), "fta": ("fta",), "orb": ("orb",), "drb": ("drb",),
        "ast": ("ast",), "stl": ("stl",), "blk": ("blk",), "tov": ("tov", "tov_team")}
SIDE_KEYS = tuple(_BOX) + ("pf",)
KEYS = SIDE_KEYS + tuple(f"opp_{k}" for k in SIDE_KEYS) + ("points_for", "points_against", "possessions", "opp_possessions", "seconds")


def empty() -> Dict[str, int]:
    return {k: 0 for k in KEYS}


def _add(target: Dict[str, int], delta: Dict[str, int]) -> None:
    for key, value in delta.items():
        target[key] += value


def tip_off_starters(game: Dict[str, Any], events: Iterable[Event], is_fbcyl: bool) -> Dict[str, str]:
    """Player id -> team id of the five of each team at the tip-off. ``events`` in any order (they are put in the game's: clock, then line)."""
    ordered = [e for e in sorted(events, key=lambda e: (e.elapsed, e.num)) if not e.deleted]
    by_moves = fbcyl_starters(ordered)
    # a team whose WHOLE five of the tip-off the feed writes (five entries at 0:00 of the 1st period, as FBCYL does) starts with those and nobody else: a bench player whose
    # first move is a technical foul is not a sixth starter (review of #1218). FEB does not write its five: one change at 0:00 is not it, and a player who plays from the
    # tip-off without an entry line is a starter
    entered = {}
    for e in ordered:
        if e.kind == "sub_in" and e.period == 1 and e.elapsed == 0 and e.player_id and e.team_id:
            entered.setdefault(str(e.team_id), set()).add(str(e.player_id))
    by_moves = {team: entered[str(team)] if len(entered.get(str(team), ())) >= 5 else players for team, players in by_moves.items()}
    if is_fbcyl:
        return {str(pid): str(team) for team, players in by_moves.items() for pid in players}
    out: Dict[str, str] = {}
    for team in (game.get("BOXSCORE") or {}).get("TEAM") or []:
        team_id = str(team.get("id"))
        flagged = starters(team)
        # a box without exactly five ``inn`` (none, or a source that flags only some, review of #1226): who the moves say
        for pid in flagged if len(flagged) == 5 else by_moves.get(team_id, set()):
            out[str(pid)] = team_id
    return out


@dataclass
class _Stint:
    key: Optional[Key]                      # the five on court, None without exactly five
    stats: Dict[str, int] = field(default_factory=empty)


@dataclass
class OnOff:
    team_ids: List[str]
    score: Dict[str, int]
    game_seconds: int
    stints: Dict[str, List[_Stint]]                 # per team, the fives in the order they played
    players: Dict[str, Dict[str, Any]]              # player id -> {"team", "on", "off"}
    team_totals: Dict[str, Dict[str, int]]

    @property
    def fives(self) -> Dict[str, Dict[Key, Dict[str, int]]]:
        return {team: {k: {key: v for key, v in c.items() if key != "segments"} for k, c in self.combinations(team, 5).items()} for team in self.team_ids}

    @property
    def gap(self) -> Dict[str, Dict[str, int]]:
        out = {team: empty() for team in self.team_ids}
        for team in self.team_ids:
            for stint in self.stints[team]:
                if stint.key is None:
                    _add(out[team], stint.stats)
        return out

    def combinations(self, team: str, size: int) -> Dict[Key, Dict[str, int]]:
        """Every combination of ``size`` players of the team that shared the court, with its counters and ``segments``: the times it came on court together (a change
        that keeps all of them on court does not start a new one). A stretch without five does not split it: a change is two lines, and between them the team has four."""
        out: Dict[Key, Dict[str, int]] = {}
        previous: Key = ()
        for stint in self.stints[team]:
            if stint.key is None:
                continue
            for combo in subsets(stint.key, size):
                bucket = out.setdefault(combo, {**empty(), "segments": 0})
                _add(bucket, stint.stats)
                if not set(combo) <= set(previous):
                    bucket["segments"] += 1
            previous = stint.key
        return out


class _Replay:
    """The state of the replay: the stint each team is in, the ON/OFF of each player and, per line number, where each team and player was (for the possessions)."""

    def __init__(self, team_ids: List[str], starters_of: Dict[str, str], events: List[Event]) -> None:
        self.team_ids = team_ids
        self.game = LiveGame([(t, t) for t in team_ids], {}, starters=starters_of)
        self.stints: Dict[str, List[_Stint]] = {t: [] for t in team_ids}
        # every player of the game from the start: one who first appears late was OFF until then (ON + OFF is always her team)
        self.players: Dict[str, Dict[str, Any]] = {pid: {"team": team, "on": empty(), "off": empty()} for pid, team in starters_of.items() if team in team_ids}
        for e in events:
            if e.player_id and e.team_id in team_ids and e.player_id not in self.players:
                self.players[e.player_id] = {"team": e.team_id, "on": empty(), "off": empty()}
        # the court of each player for the rotations (#1216): she started, her stints (times she came on court) and the game-seconds she came on or off at
        for pid, player in self.players.items():
            started = pid in starters_of
            player.update(started=started, stints=int(started), changes=[], _on=started)
        self.totals = {t: empty() for t in team_ids}
        self.at_line: Dict[int, Tuple[Dict[str, _Stint], Dict[str, bool]]] = {}
        self._sync()

    def _five(self, team: str) -> Optional[Key]:
        on = tuple(sorted(pid for pid, p in self.game.players.items() if p.on_court and p.team_id == team))
        return on if len(on) == 5 else None

    def _sync(self) -> None:
        """Open a new stint for a team whose five changed."""
        for team in self.team_ids:
            key = self._five(team)
            if not self.stints[team] or self.stints[team][-1].key != key:
                self.stints[team].append(_Stint(key))

    def credit(self, team: str, delta: Dict[str, int], where: Optional[Tuple[Dict[str, _Stint], Dict[str, bool]]] = None) -> None:
        """``delta`` (the counters of ``team``'s side, already prefixed) to the team, to its stint and to its players ON or OFF, now or at a recorded line."""
        stints, on_court = where or ({t: self.stints[t][-1] for t in self.team_ids}, {pid: p.on_court for pid, p in self.game.players.items()})
        _add(self.totals[team], delta)
        _add(stints[team].stats, delta)
        for pid, player in self.players.items():
            if player["team"] == team:
                _add(player["on" if on_court.get(pid) else "off"], delta)


def _side(before: Dict[str, Any], after: Dict[str, Any], team: str) -> Dict[str, int]:
    """What the event changed in the box of ``team``: its counters, its fouls and its points."""
    out = {key: sum(after["stats"][team][s] - before["stats"][team][s] for s in sources) for key, sources in _BOX.items()}
    out["pf"] = after["fouls"][team] - before["fouls"][team]
    out["points"] = after["score"][team] - before["score"][team]
    return out


def _state(game: LiveGame) -> Dict[str, Any]:
    # the fouls as the box counts them: every foul of a player (``pf`` of each player), not only the team fouls of the bonus (``fouls_game``)
    fouls = {t: sum(p.pf for p in game.players.values() if p.team_id == t) for t in game.teams}
    return {"stats": {t: dict(team.stats) for t, team in game.teams.items()}, "fouls": fouls, "score": dict(game.score)}


def _apply(replay: _Replay, event: Event) -> None:
    game = replay.game
    seconds = event.elapsed - game.elapsed
    if seconds > 0:
        for team in replay.team_ids:
            replay.credit(team, {"seconds": seconds})
    before = _state(game)
    game.apply(event)
    replay._sync()
    after = _state(game)
    for team in replay.team_ids:
        other = next(t for t in replay.team_ids if t != team)
        mine, theirs = _side(before, after, team), _side(before, after, other)
        delta = {k: mine[k] for k in SIDE_KEYS}
        delta.update({f"opp_{k}": theirs[k] for k in SIDE_KEYS})
        delta.update(points_for=mine["points"], points_against=theirs["points"])
        if any(delta.values()):
            replay.credit(team, delta)
    replay.at_line[event.num] = ({t: replay.stints[t][-1] for t in replay.team_ids}, {pid: p.on_court for pid, p in game.players.items()})
    _note_changes(replay, event)


def _note_changes(replay: _Replay, event: Event) -> None:
    """Who came on or off the court with ``event``: a new stint for who came on, the game-second for both."""
    for pid, player in replay.players.items():
        known = replay.game.players.get(pid)
        on = bool(known and known.on_court)
        if on != player["_on"]:
            player["_on"] = on
            player["changes"].append(event.elapsed)
            player["stints"] += int(on)


def game_onoff(game_doc: Dict[str, Any], is_fbcyl: bool) -> Optional[OnOff]:
    """The ON/OFF of a finished FEB or FBCYL game, or None when it has no two teams with play-by-play."""
    view, analysis = game_teams(game_doc), analyse_game(game_doc)
    if view is None or analysis is None:
        return None
    team_ids = view[1]
    events = [e for e in sorted(game_events(game_doc, is_fbcyl), key=lambda e: (e.elapsed, e.num)) if not e.deleted]
    replay = _Replay(team_ids, tip_off_starters(game_doc, events, is_fbcyl), events)
    for event in events:
        _apply(replay, event)
    _credit_possessions(replay, analysis.possessions, [e.num for e in events])
    return OnOff(team_ids, dict(replay.game.score), replay.game.elapsed, replay.stints, replay.players, replay.totals)


def _credit_possessions(replay: _Replay, possessions: Iterable[Any], order: List[int]) -> None:
    """Each counted possession to the fives and players where they were at the line that ended it (the last line applied before it when that one was not applied)."""
    position = {num: i for i, num in enumerate(order)}
    for possession in possessions:
        if not possession.counted:
            continue
        where = replay.at_line.get(possession.end_num)
        if where is None:
            earlier = [num for num in order if position[num] <= position.get(possession.end_num, -1)]
            where = replay.at_line[earlier[-1]] if earlier else None
        other = next(t for t in replay.team_ids if t != possession.team_id)
        replay.credit(possession.team_id, {"possessions": 1}, where)
        replay.credit(other, {"opp_possessions": 1}, where)


def inout_blocks(onoff: OnOff, player_id: str, team_id: str) -> Dict[str, Dict[str, float]]:
    """``{"in", "out"}`` of a player in the counters of the IN/OUT (the names of ``KEYS``, ``minutes``, ``possessions`` and ``opp_possessions``). A player of the
    team who never appeared in the moves was OFF the whole game."""
    player = onoff.players.get(str(player_id))
    on = player["on"] if player else empty()
    off = player["off"] if player else onoff.team_totals.get(str(team_id), empty())

    def block(bucket: Dict[str, int]) -> Dict[str, float]:
        out: Dict[str, float] = {k: v for k, v in bucket.items() if k != "seconds"}
        out["minutes"] = bucket["seconds"] / 60.0
        return out
    return {"in": block(on), "out": block(off)}


def _rate(part: float, whole: float, scale: float = 100.0, digits: int = 1) -> float:
    return round(part / whole * scale, digits) if whole > 0 else 0.0


def lineup_row(bucket: Dict[str, int]) -> Dict[str, Any]:
    """The figures of a combination in one game as the lineups publish them: the counters, the minutes, the possessions of each side and the ratios (ORtg over the own
    possessions, DRtg over the rival's, #1215; the Four Factors of ``config/formulas.json``)."""
    fgm, fga = bucket["fgm_2"] + bucket["fgm_3"], bucket["fga_2"] + bucket["fga_3"]
    ortg, drtg = _rate(bucket["points_for"], bucket["possessions"]), _rate(bucket["points_against"], bucket["opp_possessions"])
    return {
        "points_for": bucket["points_for"], "points_against": bucket["points_against"], "plus_minus": bucket["points_for"] - bucket["points_against"],
        "possessions": bucket["possessions"], "opp_possessions": bucket["opp_possessions"], "ortg": ortg, "drtg": drtg, "net_rating": round(ortg - drtg, 1),
        "efg_pct": _rate(fgm + 0.5 * bucket["fgm_3"], fga), "tov_pct": _rate(bucket["tov"], fga + FT_POSSESSION_COST * bucket["fta"] + bucket["tov"]),
        "orb_pct": _rate(bucket["orb"], bucket["orb"] + bucket["opp_drb"]), "ftr": _rate(bucket["fta"], fga, 1.0, 2),
        "fgm": fgm, "fga": fga, "fg3m": bucket["fgm_3"], "fg3a": bucket["fga_3"], "ftm": bucket["ftm"], "fta": bucket["fta"], "orb": bucket["orb"], "opp_drb": bucket["opp_drb"],
        "drb": bucket["drb"], "trb": bucket["orb"] + bucket["drb"], "ast": bucket["ast"], "stl": bucket["stl"], "blk": bucket["blk"], "tov": bucket["tov"], "pf": bucket["pf"],
        "minutes": round(bucket["seconds"] / 60.0, 1), "games_played": 1, "segments_count": bucket.get("segments", 0),
    }


def fbcyl_licences(game: Dict[str, Any]) -> Dict[str, str]:
    """``actorId`` -> ``licenseId`` of the moves of an FBCYL game: the actor changes from game to game, the licence is the player's (the key of the lineups)."""
    return {str(m["actorId"]): str(m["licenseId"]) for m in game.get("moves") or [] if m.get("actorId") is not None and m.get("licenseId")}
