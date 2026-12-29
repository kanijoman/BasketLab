"""What each move of a FBCYL play-by-play is, by its ``idMove`` (issues #446, #1439).

The number decides, not the words: ``msstats`` writes Castilian, the streaming service Catalan («Cistella de 2») and a type the site has not named yet comes as its own number («571, 1a falta»).
The two readers of the feed take it from here: ``fbcyl_adapter`` (the FEB document the live engine reads) and ``events_fbcyl`` (the events of the web's play-by-play).

There are two scoresheets (counted on the archive, 1,116 games, 29/12/2026). Primera Nacional Femenina writes full statistics and every foul of a player is 531 «Falta»; the other
competitions write a basic one, with a code per foul and penalty («Personal 2 tiros libres»). A foul is told with FEB's word for it, so ``events`` is the only place that says what it is worth.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

_TEXTS = {
    92: "Canasta de 1", 93: "Canasta de 2", 94: "Canasta de 3", 96: "Intento fallado de 1", 97: "Intento fallado de 2", 98: "Intento fallado de 3",
    100: "Mate", 101: "Rebote ofensivo", 102: "Tapón", 103: "Recuperación", 104: "Rebote defensivo", 106: "Pérdida", 107: "Asistencia", 110: "Falta recibida",
    112: "Entra al campo", 113: "Tiempo muerto", 115: "Sale del campo", 116: "Fin de período", 178: "Salto ganado", 179: "Salto perdido", 533: "Mate fuera",
}
# 565, 566, 570 and 571 have no name in the site: deduced from the archive (they start with the FIBA rules of October 2026, #1451; see docs/DATA_FORMATS.md)
_FOULS = {
    531: "Personal", 159: "Personal", 160: "Personal", 161: "Personal", 162: "Personal", 163: "Personal",
    596: "Personal",                                                    # «Falta de servicio»: the throw-in foul, a personal one (FIBA 34.1.2)
    109: "Ofensiva",
    165: "Antideportiva", 166: "Antideportiva", 168: "Antideportiva",
    570: "Disruptiva", 571: "Disruptiva",
    173: "Técnica", 537: "Técnica", 538: "Técnica", 540: "Técnica", 543: "Técnica", 544: "Técnica", 545: "Técnica", 547: "Técnica",
    565: "Técnica Categoría 2", 566: "Técnica Categoría 2",
    549: "Descalificante", 563: "Descalificante",
    171: "Descalificante sin falta de equipo",
    200: "Descalificado del partido",                                   # the GD mark of the scoresheet: it follows the sanction that disqualifies, it is not one more
}
# The free throws of each code, from its name in the site and, for the ones without it, from the ones that follow (they are the ones announced in 93 to 100 % of the fouls of every code). Not here:
# 531 «Falta», which does not say it, and the penalties that cancel each other («compensada», «TL Comp»: 163, 168, 173, 543, 547, 563). These bring none, but 0 would be a foul that gives the ball
_FREE_THROWS = {159: 0, 109: 0, 160: 1, 165: 1, 537: 1, 540: 1, 544: 1, 565: 1, 566: 1, 570: 1, 596: 1, 161: 2, 166: 2, 538: 2, 545: 2, 549: 2, 571: 2, 162: 3}
# A code that is in neither table is told by its words (without accents: the stored data has mojibake); any other move that counts a foul («999, 1a falta», «999, 6foul») is a personal one
_WORDS = (("antideportiva", "Antideportiva"), ("disruptiva", "Disruptiva"), ("flagrante", "Flagrante"), ("sin falta de equipo", "Descalificante sin falta de equipo"),
          ("descalif", "Descalificante"), ("cnica", "Técnica"), ("falta en ataque", "Ofensiva"), ("falta", "Personal"), ("personal", "Personal"), ("foul", "Personal"))


def spanish(move: Dict[str, Any]) -> str:
    """The text of a move as ``msstats`` writes it, whatever language the feed spoke."""
    return _TEXTS.get(move.get("idMove")) or str(move.get("move") or "")


def foul_word(move: Dict[str, Any]) -> Optional[str]:
    """FEB's word for the foul of a move (``FALTA <word>``); None when it is not a foul of who makes it («Falta recibida» is the same foul, told by who suffers it)."""
    code, low = move.get("idMove"), str(move.get("move") or "").lower()
    if code in _FOULS or code in _TEXTS or "falta recibida" in low:
        return _FOULS.get(code)
    return next((word for words, word in _WORDS if words in low), None)


def free_throws(move: Dict[str, Any]) -> Optional[int]:
    """The free throws the foul of a move brings; None when nobody says it or the penalty was cancelled: the ball stays where it was."""
    return _FREE_THROWS.get(move.get("idMove"))


def bench_name(move: Dict[str, Any]) -> str:
    """Who gets a foul of nobody on court, with FEB's names."""
    return "Entrenador" if "entrenador" in str(move.get("move") or "").lower() else "Banquillo"
