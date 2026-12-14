"""The ratings of a whole season of a source (#1101, point 3; decision of 01/12/2026): the Kalman ratings (``live_prep.team_rating``) of every game of the competitions of one source, sex and
season, which ``web-data-ext`` publishes already computed for each of them. The NCAA publishes one competition per conference and each kept only the games whose HOME team belongs to it: alone, a
conference saw a median 83 % of the games of its teams (before #1354, which keeps a cross-conference game in both) and cannot weigh one conference against another.

The games are those the web has rows of: both teams Division I (a team that is not has no row) and a final score. They are played in order (the date of the header, then the ``_id``, as
``forecast/gameLog`` sorts them), the home team first; a game kept by two competitions counts once. The headers are read, never the play-by-play.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from src.live_prep.game_sources import play_key
from src.live_prep.team_rating import TeamRatings

RATINGS_FORMAT = 1
_FIELDS = {"HEADER.TEAM.id": 1, "HEADER.TEAM.pts": 1, "HEADER.TEAM.division1": 1, "HEADER.starttime": 1}


def _games(db: Any, collections: Iterable[str]) -> Dict[str, Any]:
    games: Dict[str, Any] = {}
    for name in collections:
        for doc in db[name].find({"HEADER.TEAM.pts": {"$exists": True}}, _FIELDS):
            teams = (doc.get("HEADER") or {}).get("TEAM") or []
            if len(teams) != 2 or any(t.get("pts") in (None, "") or t.get("division1") is False for t in teams):
                continue
            games.setdefault(str(doc["_id"]), (play_key(doc["HEADER"].get("starttime")), [str(t["id"]) for t in teams], float(teams[0]["pts"]) - float(teams[1]["pts"])))
    return games


def source_ratings(db: Any, collections: Iterable[str]) -> Optional[Dict[str, Any]]:
    """The ratings payload of ``collections`` (one source, sex and season), or ``None`` when they have no game: every team with ``[rating, variance]`` and what the home court was learnt from."""
    names = sorted(collections)
    games = _games(db, names)
    if not games:
        return None
    ratings = TeamRatings()
    for _id, (_, (home, away), margin) in sorted(games.items(), key=lambda item: (item[1][0], item[0])):
        ratings.update(home, away, margin)
    return {"format": RATINGS_FORMAT, "collections": names, "games": len(games), "home": ratings.home_state(),
            "teams": {team: [ratings.rating(team), ratings.variance(team)] for team in sorted(ratings.known())}}
