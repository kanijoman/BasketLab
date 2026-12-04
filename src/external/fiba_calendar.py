"""The calendar of a FIBA competition (#1233; decision of 04/12/2026, built for the EuroLeague Women 2026/27): the group phase being played, in the format of the calendars of FEB and FBCYL
(``local_data.calendar_export``) so the preview and the simulation read them the same, each game with its ``group``.

It comes from the listing of the event the refresh keeps (``FibaSource.schedule``, ``archive-ext/fiba/schedule.json``). The phase is the first round of groups with a game still to play between two known
teams (none: no calendar; the knockouts never are in it, no playoffs). Each of its groups is a league: its games and those of the group phase before between two of its teams that do not meet again
in it (the results FIBA carries over: the second phase of the EuroLeague Women plays only the games between teams of different groups of origin). A played game is a result with the score of the archive
when it has the game, else that of the page; the rest are to play (``scheduled``). The kick-off is in Madrid time; one whose time the page has not fixed says its day alone (``YYYY-MM-DD``). The round is
the order of the week with games, from the first one of the calendar.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from src.local_data.export import FORMAT
from src.market.canonical import source_id

_MADRID = ZoneInfo("Europe/Madrid")


def _team(team: Dict[str, Any]) -> str:
    return source_id("fiba", team["org_id"])                       # the id of the team in the rows (``fiba_canonical``)


def _start(game: Dict[str, Any]) -> str:
    if not game["timed"]:
        return game["start"][:10]                                    # the matchday, in the time of the venue: the hour is not fixed yet
    return datetime.fromisoformat(game["start_utc"] + "+00:00").astimezone(_MADRID).strftime("%Y-%m-%dT%H:%M")


def _match(game: Dict[str, Any], group: str, archived: Dict[str, List[int]]) -> Dict[str, Any]:
    home, away = game["teams"]
    match_id = source_id("fiba", game["game_id"])
    score = archived.get(match_id) or (list(game["score"]) if game["finished"] and game["score"] else None)
    return {"code": str(game["game_id"]), "match_id": match_id, "group": group, "kind": "result" if score else "scheduled", "start": _start(game),
            "home": {"id": _team(home), "name": home["name"]}, "away": {"id": _team(away), "name": away["name"]}, "score": score}


def _groups(games: List[Dict[str, Any]], order: int) -> Dict[str, List[Dict[str, Any]]]:
    """The games of each group of the phase ``order``, with those carried over from the group phase before."""
    phase = [g for g in games if g["phase"]["order"] == order]
    before = max((g["phase"]["order"] for g in games if g["phase"]["group_phase"] and g["phase"]["order"] < order), default=None)
    meet = {frozenset(_team(t) for t in g["teams"]) for g in phase}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for game in phase:
        out.setdefault(game["group"], []).append(game)
    for group, own in out.items():
        teams = {_team(t) for g in own for t in g["teams"]}
        own.extend(g for g in games if g["phase"]["order"] == before and {_team(t) for t in g["teams"]} <= teams and frozenset(_team(t) for t in g["teams"]) not in meet)
    return out


def event_calendar(schedule: Optional[Dict[str, Any]], entry: Dict[str, Any], collection: str, archived: Dict[str, List[int]]) -> Optional[Dict[str, Any]]:
    """The calendar payload of the event of ``entry`` (``collection`` is its competition), or ``None`` when the schedule does not keep it or it has no group phase with a game to play. ``archived``: the
    score (home, away) of the games the archive has, by ``match_id``."""
    games = [g for g in ((schedule or {}).get("events") or {}).get(entry["fiba"]["event"]) or [] if len(g["teams"]) == 2]
    playing = sorted({g["phase"]["order"] for g in games if g["phase"]["group_phase"] and not g["finished"]})
    if not playing:
        return None
    matches = [_match(g, group, archived) for group, own in sorted(_groups(games, playing[0]).items()) for g in own]
    first = min(date.fromisoformat(m["start"][:10]) for m in matches)
    weeks = sorted({(date.fromisoformat(m["start"][:10]) - first).days // 7 for m in matches})
    for m in matches:
        m["round"] = 1 + weeks.index((date.fromisoformat(m["start"][:10]) - first).days // 7)
    matches.sort(key=lambda m: (m["round"], m["start"], m["code"]))
    return {"format": FORMAT, "collection": collection, "league": "fiba", "games": len(matches), "ties_allowed": False, "matches": matches}
