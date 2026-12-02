"""The rating a team starts the season with: its final rating of the previous one, by ``teamCode`` (issue #825).

The ids of the teams change every season, the ``teamCode`` does not. Measured on 1,106 games of 4 season transitions: log loss of the prior win probability 0.5486 -> 0.5366, and the
accuracy of a team's first 3 games 61.7 % -> 72.2 %. Only FEB (FBCYL games carry no ``teamCode``). Teams with no link (new, promoted, relegated) start at 0 as always.
The rating only needs the final score, so the header of each game is read, not its play-by-play.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from .club_fetcher import normalize_club
from .game_sources import is_knockout, is_fbcyl, play_key
from .season_seed import CompetitionSeeds, Game, GroupSeason, group_of, parse_collection, seeds_for
from .team_rating import TeamRatings

log = logging.getLogger(__name__)
_YEARS = re.compile(r"(?<!\d)(20\d\d)_(20\d\d)(?!\d)")


def _previous_season(name: str) -> str:
    """``X_2026_2027_Liga_Regular_A`` -> ``X_2025_2026_``: the prefix every league of the previous season starts with ('' when the name has no season)."""
    match = _YEARS.search(name)
    if not match or int(match.group(2)) != int(match.group(1)) + 1:
        return ""
    return f"{name[:match.start()]}{int(match.group(1)) - 1}_{int(match.group(2)) - 1}_"


def previous_collections(handler: Any, collection: str) -> List[str]:
    """The regular-league collections (every group) of the same competition one season before."""
    prefix = _previous_season(collection)
    if not prefix or is_fbcyl(collection):
        return []
    names = handler.repository.connection.get_database().list_collection_names()
    return sorted(n for n in names if n.startswith(prefix) and "Liga_Regular" in n and not is_knockout(n))


class Carry(NamedTuple):
    ratings: Dict[str, float]   # teamCode -> final rating of the previous season
    ids: Dict[str, str]         # teamCode -> the team id of that season (its page tells the club, #862)
    seeds: Optional[CompetitionSeeds] = None    # what a team that was promoted, relegated or is new starts with (#1168); None outside the ladder of FEB


def _final_by_code(mongo_collection: Any) -> Tuple[Dict[str, float], Dict[str, str]]:
    fields = {"HEADER.TEAM.id": 1, "HEADER.TEAM.pts": 1, "HEADER.TEAM.teamCode": 1, "HEADER.starttime": 1}
    games = sorted((play_key(g["HEADER"].get("starttime")), str(g["_id"]), g["HEADER"]["TEAM"]) for g in mongo_collection.find({"HEADER.TEAM.pts": {"$exists": True}}, fields))
    ratings, codes = TeamRatings(), {}
    for _, _, teams in games:
        if len(teams) != 2 or any(t.get("pts") in (None, "") for t in teams):
            continue
        ids = [str(t["id"]) for t in teams]
        codes.update({i: str(t["teamCode"]) for i, t in zip(ids, teams) if t.get("teamCode")})
        ratings.update(ids[0], ids[1], float(teams[0]["pts"]) - float(teams[1]["pts"]))      # FEB's header lists the home team first
    return {code: ratings.rating(i) for i, code in codes.items()}, {code: i for i, code in codes.items()}


def history_for(handler: Any, gender: str, season: int) -> List[GroupSeason]:
    """Every regular league of the ladder of ``gender`` before ``season``, read from the headers of its games (the rating only needs the final score)."""
    fields = {"HEADER.TEAM.id": 1, "HEADER.TEAM.pts": 1, "HEADER.TEAM.teamCode": 1, "HEADER.starttime": 1}
    out: List[GroupSeason] = []
    for name in sorted(handler.repository.connection.get_database().list_collection_names()):
        parsed = parse_collection(name)
        if not parsed or parsed[0] != gender or parsed[2] >= season or is_fbcyl(name):
            continue
        docs = sorted((play_key(g["HEADER"].get("starttime")), str(g["_id"]), g["HEADER"]["TEAM"])
                      for g in handler.repository.connection.get_collection(name).find({"HEADER.TEAM.pts": {"$exists": True}}, fields))
        games = [Game(str(t[0]["id"]), str(t[1]["id"]), t[0].get("teamCode"), t[1].get("teamCode"), float(t[0]["pts"]), float(t[1]["pts"]))
                 for _, _, t in docs if len(t) == 2 and all(x.get("pts") not in (None, "") for x in t)]
        group = group_of(name, games)
        if group:
            out.append(group)
    return out


def _seeds(handler: Any, collection: str) -> Optional[CompetitionSeeds]:
    parsed = parse_collection(collection)
    return seeds_for(history_for(handler, parsed[0], parsed[2]), parsed[0], parsed[1], parsed[2]) if parsed else None


def carry_for(handler: Any, collection: str) -> Carry:
    """The final ratings (by teamCode) of the previous season and the id each team had then; empty when there is none or anything fails (a package never depends on it)."""
    try:
        seen: Dict[str, List[float]] = {}
        ids: Dict[str, str] = {}
        for name in previous_collections(handler, collection):
            found, found_ids = _final_by_code(handler.repository.connection.get_collection(name))
            mean = sum(found.values()) / len(found) if found else 0.0
            for code, rating in found.items():                  # each group on its own scale (#1130): centred before the groups are put together
                seen.setdefault(code, []).append(rating - mean)
            ids.update(found_ids)
        carry = Carry({code: sum(values) / len(values) for code, values in sorted(seen.items())}, ids, None)
    except Exception as exc:  # noqa: BLE001 - the carry only refines the prior
        log.warning("no carry-over ratings for %s: %s", collection, exc)
        return Carry({}, {}, None)
    try:
        return carry._replace(seeds=_seeds(handler, collection))
    except Exception as exc:  # noqa: BLE001 - an old collection that cannot be read costs the seeds, never the carry of last season
        log.warning("no seeds for %s: %s", collection, exc)
        return carry


def carry_ratings(handler: Any, collection: str) -> Dict[str, float]:
    return carry_for(handler, collection).ratings


class ClubLinker:
    """Links a team that has not played yet to its teamCode of last season through the CLUB shown on its team page (issue #862).

    The pages of last season's teams are read once, and only when the first unlinked team asks: the rest of the time (a season under way) nobody pays for them.
    A club shared by two teams of last season is ambiguous and links nothing."""

    def __init__(self, carry: Carry, club_of: Callable[[str], Optional[str]]) -> None:
        self._carry, self._club_of = carry, club_of
        self._by_club: Optional[Dict[str, str]] = None

    def _previous(self) -> Dict[str, str]:
        if self._by_club is None:
            clubs: Dict[str, set] = {}
            for code, team_id in self._carry.ids.items():
                key = normalize_club(self._club_of(team_id))
                if key:
                    clubs.setdefault(key, set()).add(code)
            self._by_club = {key: next(iter(codes)) for key, codes in clubs.items() if len(codes) == 1}
        return self._by_club

    def code_of(self, team_id: str) -> Optional[str]:
        if not self._carry.ratings:
            return None
        key = normalize_club(self._club_of(team_id))
        return self._previous().get(key) if key else None
