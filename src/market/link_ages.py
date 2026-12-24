"""Whether a person can be of the age a competition asks for (#978, #1025, #1125, #1406), for the players a source gives no date of birth of. Pure functions."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional, Sequence, Tuple

SENIOR = "senior"
AGE_LIMITS = {"U12": 12, "U14": 14, "U16": 16, "U18": 18}        # a U16 of the season that starts in S was born in S-15 or later (FEB's cadete championships: 14 or 15 years old); one year of tolerance
YOUTH_SPAN = 6                                                    # and nobody plays a youth category more than four years before her own two: the youngest of the rosters had 8 years in U12, 12 in U16 and 13 in U18
SENIOR_MIN_AGE = 13


def _births_of(periods: Iterable[Sequence[Any]]) -> Optional[Tuple[int, int]]:
    """The first and the last year of birth of somebody who played ALL these ``[age group, season]`` pairs: a youth category has an upper age by regulation and a lower one in practice, a senior one only a
    minimum. ``None`` when no pair says an age."""
    ranges = [(s - AGE_LIMITS[g], s - AGE_LIMITS[g] + YOUTH_SPAN) if g in AGE_LIMITS else (0, s - SENIOR_MIN_AGE) for g, s in periods if g in AGE_LIMITS or g == SENIOR]
    return (max(low for low, _ in ranges), min(high for _, high in ranges)) if ranges else None


def age_fits(player: Dict[str, Any], person: Dict[str, Any]) -> Optional[bool]:
    """Whether the FEB ``person`` can be of the age of the categories the ``player`` plays (``periods``). With a date of birth it says yes or no; without one, the categories and the seasons she played in FEB
    (``played``) can only say no: thousands of persons are of the right age. ``None`` when nothing says."""
    asked = _births_of(player.get("periods", []))
    if not asked:
        return None
    years = {int(b[:4]) for b in person.get("births", []) if str(b)[:4].isdigit()}
    if years:
        return any(asked[0] <= y <= asked[1] for y in years)
    played = _births_of(person.get("played", []))
    return False if played and max(asked[0], played[0]) > min(asked[1], played[1]) else None
