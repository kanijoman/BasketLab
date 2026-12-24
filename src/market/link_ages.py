"""Whether a person can be of the age a competition asks for (#978, #1025, #1125), for the players a source gives no date of birth of. Pure functions."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

SENIOR = "senior"
AGE_LIMITS = {"U12": 12, "U14": 14, "U16": 16, "U18": 18}        # a U16 of the season that starts in S was born in S-15 or later (FEB's cadete championships: 14 or 15 years old); one year of tolerance
SENIOR_MIN_AGE = 13


def age_fits(player: Dict[str, Any], births: Iterable[str]) -> Optional[bool]:
    """Whether a birth of the FEB person fits a category the player plays in a season (``None`` when the birth or the category is unknown): a youth category has an upper age by regulation, a senior one a minimum."""
    years = {int(b[:4]) for b in births if str(b)[:4].isdigit()}
    if "periods" in player:
        checks = [(g, s) for g, s in player["periods"] if g in AGE_LIMITS or g == SENIOR]
    else:                                                                       # a player without the pairs: every category with every season
        checks = [(group, season) for group in player.get("age_groups", []) for season in player.get("seasons", []) if group in AGE_LIMITS or group == SENIOR]
    if not years or not checks:
        return None
    return all(any(y >= s - AGE_LIMITS[g] for y in years) if g in AGE_LIMITS else any(y <= s - SENIOR_MIN_AGE for y in years) for g, s in checks)
