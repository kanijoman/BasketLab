"""The minimum populations, «who counts», one registry with names (#1159): ``config/populations.json``, read here and by the web (``frontend/src/lib/populations.ts``).

* ``ranking``: a player enters a ranking with at least ``share_of_median`` of the median volume per game of his team, the median over the players with ``median_min_games`` games or more;
* ``quartiles``: the quartiles of the players (individual scouting) count the players with ``min_games`` games or more;
* ``talent``: a player of Talent played enough (``eligible``) with ``min_minutes_per_game`` minutes per game, ``min_team_games_share`` (a fraction ``[n, d]``) of the games of his team and
  ``min_games`` games;
* ``live_league``: the league distribution of the live engine counts the players with ``min_seconds`` seconds or more.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

_PATH = Path(__file__).resolve().parents[2] / "config" / "populations.json"
POLICIES: Dict[str, Dict[str, Any]] = json.loads(_PATH.read_text(encoding="utf-8"))["policies"]


def policy(name: str) -> Dict[str, Any]:
    """The policy ``name``; an unknown one is a ``KeyError`` (never a default)."""
    return POLICIES[name]
