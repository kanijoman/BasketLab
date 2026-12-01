"""The calendar of a conference of the NCAA (#1101, point 3; decision of 01/12/2026): the league games between two of its teams, played and to play, in the format of the calendars of FEB and FBCYL
(``local_data.calendar_export``) so the preview and the simulation read them the same.

They come from the scoreboards the refresh keeps (``NcaaSource.schedule``, ``archive-ext/ncaa/schedule.json``): a game of the conference (``conference_game``) that is not of its tournament (the
standings count the league, no playoffs) and whose two teams play in it. A played one is a result with the score of the archive when it has the game (it is the one the rows have), else the one
of ESPN; the rest are to play (``scheduled``, as FEB and FBCYL say). The kick-off is in Madrid time, as theirs. The round is the week of the season (1 = the one of its first day). A game listed on two days (the scoreboard goes by the day of the east coast) is one.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from src.local_data.export import FORMAT
from src.market.canonical import source_id

REGULAR_LAST_DAY = (3, 15)                     # the last league games are played in the first days of March; the tournaments after them are not asked
_MADRID = ZoneInfo("Europe/Madrid")              # the calendars of the web say their kick-offs in Madrid time; ESPN gives UTC


def _start(utc: str) -> str:
    return datetime.fromisoformat(utc.replace("Z", "+00:00")).astimezone(_MADRID).strftime("%Y-%m-%dT%H:%M")


def _side(team: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": source_id("ncaa", team["id"]), "name": team["name"]}


def _match(game: Dict[str, Any], first: date, archived: Dict[str, List[int]]) -> Dict[str, Any]:
    home = next(t for t in game["teams"] if t["home"])
    away = next(t for t in game["teams"] if t is not home)
    match_id = source_id("ncaa", game["game_id"])
    played = [home["score"], away["score"]] if game["finished"] and None not in (home["score"], away["score"]) else None
    score = archived.get(match_id) or played
    return {"code": game["game_id"], "match_id": match_id, "round": 1 + (date.fromisoformat(game["date"][:10]) - first).days // 7, "kind": "result" if score else "scheduled",
            "start": _start(game["date"]), "home": _side(home), "away": _side(away), "score": score}


def _league_game(game: Dict[str, Any], conference: Optional[str] = None) -> bool:
    """A league game of a conference (``conference``, or any when ``None``): of the conference, not of its tournament, both teams in it and one at home."""
    teams = game["teams"]
    if not (game.get("conference_game") and not game.get("tournament") and len(teams) == 2 and any(t["home"] for t in teams)):
        return False
    ids = {t["conference_id"] for t in teams}
    return len(ids) == 1 and None not in ids and (conference is None or ids == {conference})


def league_games(board: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """What the schedule keeps of a scoreboard: its league games, the only ones the calendars read (the rest would make ``schedule.json`` several times bigger)."""
    return [g for g in board if _league_game(g)]


def archived_scores(collection: Any) -> Dict[str, List[int]]:
    """The score (home, away) of every game of a competition, by ``match_id``: the header has the home team first."""
    scores = {}
    for doc in collection.find({"HEADER.TEAM.pts": {"$exists": True}}, {"HEADER.TEAM.pts": 1}):
        teams = (doc.get("HEADER") or {}).get("TEAM") or []
        if len(teams) == 2 and all(t.get("pts") not in (None, "") for t in teams):
            scores[str(doc["_id"])] = [int(teams[0]["pts"]), int(teams[1]["pts"])]
    return scores


def conference_calendar(schedule: Optional[Dict[str, Any]], entry: Dict[str, Any], collection: str, archived: Dict[str, List[int]]) -> Optional[Dict[str, Any]]:
    """The calendar payload of the conference of ``entry`` (``collection`` is its competition), or ``None`` when the schedule is of another season or has no game of it. ``archived``: the score
    (home, away) of the games the archive has, by ``match_id``."""
    from src.external.ncaa_source import SEASON_FIRST_DAY

    if not schedule or str(schedule.get("season")) != str(entry["season_value"]):
        return None
    conference, first = str(entry["ncaa"]["conference_id"]), date(int(entry["season_value"]), *SEASON_FIRST_DAY)
    games: Dict[str, Dict[str, Any]] = {}
    for _day, read in sorted((schedule.get("days") or {}).get(entry["gender"], {}).items()):
        games.update({g["game_id"]: g for g in read["games"] if _league_game(g, conference)})
    if not games:
        return None
    matches = sorted((_match(g, first, archived) for g in games.values()), key=lambda m: (m["round"], m["start"], m["code"]))
    return {"format": FORMAT, "collection": collection, "league": "ncaa", "games": len(matches), "ties_allowed": False, "matches": matches}
