"""Possessions of an FBCYL team and game for the season pipeline (#432): the exact count stored in ``DERIVED`` or, without it, the box estimate.

``DERIVED.TEAM`` has the teams in the order of ``stats.teams`` (``src.pbp.game_derived``), so the index of the unwound team picks its entry.
A game that is not reliable (#390) already stores the estimate there (``possessions_source``), as in FEB.
"""
from typing import Any, Dict

from src.live_core.four_factors import FT_POSSESSION_COST


def box_estimate(team: str) -> Dict[str, Any]:
    """FGA - ORB + TOV + 0.44 * FTA of the team box ``team`` (an expression such as ``"$teams"``)."""
    data = f"{team}.data"
    return {"$add": [f"{data}.shotsOfTwoAttempted", f"{data}.shotsOfThreeAttempted", {"$multiply": [FT_POSSESSION_COST, f"{data}.shotsOfOneAttempted"]},
                     f"{data}.lost", {"$multiply": [-1, f"{data}.offensiveRebound"]}]}


def game_minutes() -> Dict[str, Any]:
    """The minutes PLAYED in an FBCYL game: its regulation, the sum of its four ``stats.periodDurationList`` quarters (a minibasket game has 4 x 8; 40 when the list does not give four
    real ones), and 5 per overtime (``stats.period`` past the fourth, #1174), as ``pbp.game_possessions.game_minutes``."""
    quarters = [{"$arrayElemAt": [{"$ifNull": ["$stats.periodDurationList", []]}, n]} for n in range(4)]          # a missing quarter is not > 0
    regulation = {"$cond": [{"$and": [{"$gt": [q, 0]} for q in quarters]}, {"$add": quarters}, 40]}
    # #1174: the pace is per 40 minutes PLAYED, as FEB's: ``stats.period`` is the last period played, and every one past the fourth is an overtime of 5 minutes
    overtimes = {"$max": [0, {"$subtract": [{"$ifNull": ["$stats.period", 4]}, 4]}]}
    return {"$add": [regulation, {"$multiply": [overtimes, 5]}]}


def per_40(possessions: Any) -> Dict[str, Any]:
    """The possessions of a game per 40 minutes of its regulation: the pace figure (ratings divide by the real count)."""
    return {"$multiply": [possessions, {"$divide": [40, "$game_minutes"]}]}


def team_possessions(index: Any, team: str) -> Dict[str, Any]:
    """The stored possessions of the team at ``index`` of the game, or the estimate of its box ``team`` when the game has no ``DERIVED``."""
    return {"$ifNull": [{"$arrayElemAt": ["$DERIVED.TEAM.possessions", index]}, box_estimate(team)]}
