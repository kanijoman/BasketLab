"""What a foul is and what it brings (issue #1451): the only place that reads FEB's word for it.

The words are the ones of the archive (259,165 lines) and the rules, the FIBA ones in force since October 2026. Two flagrant fouls, two technicals of category 1 or one of each disqualify a player (41.4);
a disruptive foul and a technical of category 2 do not add up. The unsportsmanlike foul of the seasons before, still a word of FBCYL, counts as the flagrant one, and a technical with no category as one of
category 1.
"""
from __future__ import annotations

import re
from typing import Any, Dict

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
