"""The rating a team starts a season with (#1168, #1169; criterion decided on 02/12/2026, measured on 9,709 real FEB games from game 1 of 4 seasons).

Every team has a Kalman rating (``team_rating``). At the start of a season it is seeded, by ``teamCode`` (the ids of the teams change every season):

* a team that stays in its competition starts with its FINAL rating of the previous season, centred on its group, not shrunk and with the variance of ``CARRY_VARIANCE`` (#825);
* a team that comes from another division (promoted, relegated) or from outside the ladder (new) starts with the MEAN of what the teams of its kind were worth in their first season in that division, in
  the previous seasons (a kind with fewer than ``MIN_CASES`` cases starts at 0, as before), with the variance of a team never seen;
* the ratings are NOT re-centred after each result.

The ladder is the catalogue's: ``level`` and ``gender`` of ``config/competitions.json`` (LF Endesa > LF Challenge > L.F.-2; Primera FEB > Segunda FEB > Tercera FEB). A smaller ``level`` is a higher division.
Only FEB (FBCYL games carry no ``teamCode``). Pure functions over ``GroupSeason``; ``season_carry`` reads them from the archive.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from .team_rating import CARRY_VARIANCE, P0, TeamRatings

MIN_CASES = 3
KINDS = ("stay", "promoted", "relegated", "new")
_NAME = re.compile(r"^(?P<competition>.+?)_(?P<start>20\d\d)_(?P<end>20\d\d)_Liga_Regular_(?P<group>.+)$")
_CATALOGUE = Path(__file__).resolve().parents[2] / "config" / "competitions.json"


class Game(NamedTuple):
    """One game of a regular league, home team first (FEB's header lists it so)."""
    home: str
    away: str
    home_code: Optional[str]
    away_code: Optional[str]
    home_points: float
    away_points: float


class GroupSeason(NamedTuple):
    """The games, in the order they were played, of one group of one competition and season."""
    gender: str
    level: int
    season: int
    group: str
    games: Tuple[Game, ...]


@lru_cache(maxsize=1)
def ladder() -> Dict[str, Tuple[str, int]]:
    """``{collection prefix: (gender, level)}`` of the divisions of FEB of the catalogue (``PRIMERA_FEB`` -> ``("M", 2)``)."""
    out: Dict[str, Tuple[str, int]] = {}
    for entry in json.loads(_CATALOGUE.read_text(encoding="utf-8"))["competitions"]:
        if entry.get("league", "feb") == "feb" and entry.get("level") is not None and entry.get("gender") in ("M", "F"):
            out[re.sub(r"[^\w-]", "_", entry["competition"])] = (entry["gender"], int(entry["level"]))
    return out


def parse_collection(name: str) -> Optional[Tuple[str, int, int, str]]:
    """``(gender, level, season, group)`` of a regular-league collection of a division of the ladder; ``None`` for anything else (a cup, a play-off, another competition)."""
    match = _NAME.match(name)
    if not match or int(match.group("end")) != int(match.group("start")) + 1:
        return None
    division = ladder().get(match.group("competition"))
    return (division[0], division[1], int(match.group("start")), match.group("group")) if division else None


def kind_of(level: int, prior_level: Optional[int]) -> str:
    """What a team of ``level`` is, given the level it played in the season before (``None``: nowhere in the ladder)."""
    if prior_level is None:
        return "new"
    return "stay" if prior_level == level else ("promoted" if prior_level > level else "relegated")


def final_ratings(group: GroupSeason) -> Dict[str, float]:
    """The final Kalman rating of every team with a ``teamCode`` of the group, centred on the group (each group has its own scale, #1130)."""
    ratings, codes = TeamRatings(), {}
    for game in group.games:
        ratings.update(game.home, game.away, game.home_points - game.away_points)
        codes.update({t: c for t, c in ((game.home, game.home_code), (game.away, game.away_code)) if c})
    known = {team: rating for team, rating in ratings.known().items() if team in codes}          # the centring is over the teams that have a code, as ``season_carry`` always did
    mean = sum(known.values()) / len(known) if known else 0.0
    return {str(code): known[team] - mean for team, code in codes.items() if team in known}


def _prior_levels(groups: Iterable[GroupSeason]) -> Dict[str, int]:
    return {code: g.level for g in groups for code in final_ratings(g)}


def arrival_offsets(history: Sequence[GroupSeason]) -> Dict[Tuple[str, int, str], float]:
    """``{(gender, level, kind): mean}`` of the centred final rating, in the group they joined, of the promoted, relegated and new teams of every season of ``history`` that has the season before it too.
    A kind with fewer than ``MIN_CASES`` cases is left out. Only ``history`` is read: a season never sees itself (the walk-forward has no leaks)."""
    by_season: Dict[Tuple[str, int], List[GroupSeason]] = defaultdict(list)
    for group in history:
        by_season[(group.gender, group.season)].append(group)
    arrived: Dict[Tuple[str, int, str], List[float]] = defaultdict(list)
    for (gender, season), groups in by_season.items():
        before = by_season.get((gender, season - 1))
        if not before:
            continue
        prior = _prior_levels(before)
        for group in groups:
            for code, rating in final_ratings(group).items():
                kind = kind_of(group.level, prior.get(code))
                if kind != "stay":
                    arrived[(gender, group.level, kind)].append(rating)
    return {cell: sum(values) / len(values) for cell, values in sorted(arrived.items()) if len(values) >= MIN_CASES}


class CompetitionSeeds(NamedTuple):
    """The seeds of one competition and season: ``stay`` (teamCode -> centred final rating of its previous season in the same competition), the level every teamCode played in the ladder the season
    before and the mean arrival rating of each kind of team in this competition."""
    level: int
    stay: Dict[str, float]
    prior_levels: Dict[str, int]
    offsets: Dict[str, float]

    def offset_seed(self, code: str) -> Optional[Tuple[float, float]]:
        """``(rating, variance)`` of a team that did not play in this competition last season (promoted, relegated or new); ``None`` when its kind has no mean."""
        kind = kind_of(self.level, self.prior_levels.get(code))
        return (self.offsets[kind], P0) if kind != "stay" and kind in self.offsets else None

    def seed_for(self, code: str) -> Optional[Tuple[float, float]]:
        """``(rating, variance)`` a team starts the season with, or ``None`` (it starts at 0)."""
        return (self.stay[code], CARRY_VARIANCE) if code in self.stay else self.offset_seed(code)


def seeds_for(history: Sequence[GroupSeason], gender: str, level: int, season: int) -> CompetitionSeeds:
    """The seeds of the competition of ``gender`` and ``level`` in ``season`` from the games before it (``history`` may hold later seasons: they are ignored)."""
    past = [g for g in history if g.gender == gender and g.season < season]
    last = [g for g in past if g.season == season - 1]
    seen: Dict[str, List[float]] = defaultdict(list)
    for group in (g for g in last if g.level == level):
        for code, rating in final_ratings(group).items():
            seen[code].append(rating)
    offsets = {kind: value for (g, lv, kind), value in arrival_offsets(past).items() if g == gender and lv == level}
    return CompetitionSeeds(level, {code: sum(v) / len(v) for code, v in sorted(seen.items())}, _prior_levels(last), offsets)


def group_of(name: str, games: Iterable[Game]) -> Optional[GroupSeason]:
    """The ``GroupSeason`` of a collection by its name; ``None`` when it is not a regular league of the ladder."""
    parsed = parse_collection(name)
    return GroupSeason(parsed[0], parsed[1], parsed[2], parsed[3], tuple(games)) if parsed else None
