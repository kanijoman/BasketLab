"""The seeds the web starts the ratings of a competition from (#1168; criterion of 02/12/2026 in ``live_prep.season_seed``).

The web learns the Kalman ratings from the games of the season, every team from 0. For the regular leagues of the ladder of FEB the publication adds ``{team id: [rating, variance]}`` of the teams that
have a seed (the ones that stay with their final rating of the year before; the promoted, relegated and new with the mean of their kind), found by ``teamCode``: the web has none, so Python gives the
ids of this season. A team that has not played yet has no code in the games, so it starts at 0 until its first game, as in the live packages. Only FEB: FBCYL games carry no ``teamCode``.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List

from src.live_prep.season_carry import history_for
from src.live_prep.season_seed import parse_collection, seeds_for

log = logging.getLogger(__name__)
SEEDS_FORMAT = 1


def _codes(handler: Any, name: str) -> Dict[str, str]:
    """``{team id: teamCode}`` of the teams of a collection that have one."""
    fields = {"HEADER.TEAM.id": 1, "HEADER.TEAM.teamCode": 1}
    codes: Dict[str, str] = {}
    for game in handler.repository.connection.get_collection(name).find({"HEADER.TEAM.teamCode": {"$exists": True}}, fields):
        for team in game["HEADER"]["TEAM"]:
            if team.get("teamCode"):
                codes[str(team["id"])] = str(team["teamCode"])
    return codes


def season_seeds(handler: Any, names: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """``{collection: payload}`` of the regular leagues of the ladder among ``names`` that have at least one seeded team; anything that fails publishes nothing (the web then starts every team at 0)."""
    wanted: List[str] = [n for n in names if parse_collection(n)]
    history: Dict[Any, Any] = {}
    out: Dict[str, Dict[str, Any]] = {}
    try:
        for name in wanted:
            gender, level, season, _ = parse_collection(name)
            if (gender, season) not in history:
                history[(gender, season)] = history_for(handler, gender, season)
            seeds = seeds_for(history[(gender, season)], gender, level, season)
            teams = {team: list(seed) for team, code in sorted(_codes(handler, name).items()) if (seed := seeds.seed_for(code))}
            if teams:
                out[name] = {"format": SEEDS_FORMAT, "collection": name, "league": "feb", "teams": teams}
    except Exception as exc:  # noqa: BLE001 - the seeds only refine the ratings of the web
        log.warning("no seeds published: %s", exc)
        return {}
    return out
