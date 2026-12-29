"""What a foul is and what it brings (issues #1451 and #1441): the only place that reads FEB's word for it.

The words are the ones of the archive (259,165 lines) and the rules, the FIBA ones in force since October 2026. A player is out with five fouls (41.1), and so with fewer if he is disqualified: two flagrant
fouls, two technicals of category 1 or one of each (41.4); a disruptive foul and a technical of category 2 do not add up. The unsportsmanlike foul of the seasons before, still a word of FBCYL, counts as the flagrant one, and a technical with no category as one of
category 1.

The bonus counts every foul of a player, of any kind (42.1.1), and an overtime goes on with the ones of the 4th quarter (42.1.3). A technical of the coach or the bench is not a team foul (36.3.1), nor is
leaving the bench in a fight (40.3.4).
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Mapping, Optional

from .clock import REGULATION_PERIODS

FOUL_OUT = 5                 # fouls of a player who is out
SANCTIONS_TO_GO = 2          # sanctions that add up to a disqualification

_SAID = re.compile(r"(?:^|:)\s*FALTA\s+(.*)", re.DOTALL)          # what comes after «(EQUIPO) JUGADORA: FALTA»: a name says nothing of the foul
_CATEGORY_2 = re.compile(r"CNICA CATEGOR\S* 2")
# In the order they are looked for. Accents are never required: the stored data has mojibake
_KINDS = (("SIN FALTA DE EQUIPO", "disqualified"), ("DESCALIFICADO", "disqualified"), ("ENFRENTAMIENTO", "disqualified"), ("DESCALIFICANTE", "disqualifying"), ("ANTIDEPORTIVA", "unsportsmanlike"),
          ("FLAGRANTE", "flagrant"), ("DISRUPTIVA", "disruptive"), ("OFENSIVA", "offensive"), ("CNICA", "technical"), ("PERSONAL", "personal"), ("DOBLE", "personal"))


def foul_type(text: str) -> str:
    """The kind of a foul from its line («(EQUIPO) JUGADORA: FALTA Disruptiva (Faltas: 2…») or from its bare word: ``personal``, ``offensive``, ``technical`` (category 1 or none), ``technical_2``,
    ``unsportsmanlike``, ``flagrant``, ``disruptive``, ``disqualifying``, ``disqualified`` (out with no foul of the team: leaving the bench in a fight) or ``other``."""
    upper = text.upper()
    found = _SAID.search(upper)
    said = found.group(1) if found else upper
    if _CATEGORY_2.search(said):
        return "technical_2"
    return next((kind for word, kind in _KINDS if word in said), "other")


def is_disqualified(player: Dict[str, Any]) -> bool:
    """Is a player of the snapshot out by sanction? One foul that disqualifies, or two that add up."""
    return bool(player.get("disqualified")) or player.get("unsportsmanlike", 0) + player.get("technical", 0) >= SANCTIONS_TO_GO


def sends_off(kinds: Iterable[Optional[str]]) -> bool:
    """Do the fouls of a player, by their kinds, disqualify him? The same rule read from the events, without a snapshot."""
    fouls = list(kinds)
    return any(k in ("disqualifying", "disqualified") for k in fouls) or sum(k in ("unsportsmanlike", "flagrant", "technical") for k in fouls) >= SANCTIONS_TO_GO


def can_play(player: Dict[str, Any]) -> bool:
    """Is a player of the snapshot still in the game? Neither fouled out nor disqualified; an injury is not in the feed."""
    return player["pf"] < FOUL_OUT and not is_disqualified(player)


def is_team_foul(kind: Optional[str], player_id: Optional[str]) -> bool:
    """Does a foul count for the bonus? The ones of the coach and the bench have no player."""
    return bool(player_id) and kind != "disqualified"


def bonus_fouls(by_period: Optional[Mapping[Any, int]], period: int) -> int:
    """The team fouls that count for the bonus in ``period``, from the ones of each period (its number, or its text in a snapshot)."""
    first = min(period, REGULATION_PERIODS)
    return sum(fouls for played, fouls in (by_period or {}).items() if first <= int(played) <= period)


def bonus_scope(period: int) -> str:
    """Since when ``bonus_fouls`` counts, in the words of an alert."""
    return "en el periodo" if period <= REGULATION_PERIODS else "desde el 4.º cuarto"
