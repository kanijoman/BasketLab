"""What the scoresheet of the match writes (issue #1440).

Every FBCYL competition but Primera Nacional Femenina keeps a BASIC scoresheet: shots, fouls, substitutions and timeouts, but no rebound, assist, steal or block, and no turnover but the
one of an offensive foul. The engine counted zeros and spoke about them («0 asistencias en 17 canastas»). Nothing in the document says which one it is, the match does: in the 6,138 full
scoresheets of the archive (FEB and FBCYL, 29/12/2026) somebody takes a rebound before the 14th shot, and in the 968 basic ones nobody ever does. The season of the package says it before
the match can. The possessions of a basic one are an estimate without rebounds or turnovers (``FGA + 0.44 FTA``): good to compare with the usual ones of the same competition, which are
counted alike, not as an absolute figure. Standard library only.
"""

from __future__ import annotations

from typing import Any, Dict

SHOTS_WITHOUT_REBOUND = 20                       # field goals of both teams with no rebound at all: whoever keeps the scoresheet does not write them
MISSING_FACTORS = ("tov", "orb")                 # the Four Factors a basic scoresheet cannot tell
# the rules made of what it does not write (``advice.RULES``); the ones that only mention it among other things leave it out themselves
NEEDS_FULL = {"turnover_streak", "game_flow_windows", "own_orb_player", "static_offense"}


def _rebounds(snapshot: Dict[str, Any]) -> int:
    return sum((t.get("stats") or {}).get(k, 0) for t in snapshot["teams"].values() for k in ("orb", "drb"))


def is_basic(snapshot: Dict[str, Any], expected: bool = False) -> bool:
    """Whether the match is kept with a basic scoresheet: nobody has a rebound after enough shots, or from the start when it is the ``expected`` one."""
    if _rebounds(snapshot):
        return False
    return expected or sum((t.get("stats") or {}).get(k, 0) for t in snapshot["teams"].values() for k in ("fg2a", "fg3a")) >= SHOTS_WITHOUT_REBOUND


def season_is_basic(*tables: Dict[str, Dict[str, Any]]) -> bool:
    """Whether the season of the package was kept with a basic scoresheet: none of its players (``tables``: id -> baseline) has a rebound. Without players, or if none says it, there is
    nothing to say."""
    rebounds = [player["rates"][k] for table in tables for player in table.values() for k in ("orb40", "drb40") if k in (player.get("rates") or {})]
    return bool(rebounds) and not any(rebounds)
