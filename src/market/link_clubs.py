"""Whether two club names are the same club (#978, #1127), for the players a source gives no date of birth of. Pure functions."""
from __future__ import annotations

from typing import Any, Iterable, List, Set

from src.market.link_names import PARTICLES
from src.utils.text import plain_words

_GENERIC_WORDS = frozenset({"CB", "CD", "AD", "BC", "CLUB", "BALONCESTO", "BASKET", "BASQUET", "BASKETBALL", "ESCUELA", "DEPORTIVO", "DEPORTIVA", "ASOCIACION", "SDC", "SD", "UD", "CAD", "JR", "FEM", "MASC", "FEMENINO", "MASCULINO"})
_BASKETBALL_WORDS = frozenset({"CB", "BC", "BALONCESTO", "BASKET", "BASQUET", "BASKETBALL"})
MIN_SHARED = 2                                    # words of the club in common that corroborate (or every distinctive word of one of the two names)


def club_words(club: Any) -> Set[str]:
    """The words of a club name that identify it: no initials (``C.D.``), no particles and none of the words every club has (``BALONCESTO``, ``CLUB``...)."""
    return {w for w in plain_words(club) if len(w) > 1 and w not in PARTICLES and w not in _GENERIC_WORDS}


def club_kind(club: Any) -> Set[str]:
    """The kind of club its name says (``CB`` / ``BALONCESTO`` are one: basketball; ``C.D.``, ``U.D.``... another), with the initials written apart (``C.D.``) put together."""
    kinds, run = set(), ""
    for word in [*plain_words(club), ""]:
        if len(word) == 1:
            run += word
            continue
        for token in (run, word):
            if token in _GENERIC_WORDS:
                kinds.add("BASKETBALL" if token in _BASKETBALL_WORDS else token)
        run = ""
    return kinds


def _same_kind(mine: Any, theirs: Any) -> bool:
    """A name that says its kind cannot be the club of another kind: the kinds, when both have one, must have something in common."""
    a, b = club_kind(mine), club_kind(theirs)
    return not a or not b or bool(a & b)


def club_match(mine: Iterable[str], theirs: Iterable[str]) -> List[str]:
    """The words that corroborate the club, of the pair of clubs with most: ``MIN_SHARED`` in common, or every distinctive word of one of the two names in the other (``BALONCESTO LA FLECHA``); empty if none."""
    best: Set[str] = set()
    for mine_name in mine:
        for theirs_name in theirs:
            a, b = club_words(mine_name), club_words(theirs_name)
            shared = a & b
            enough = len(shared) >= MIN_SHARED or (shared in (a, b) and _same_kind(mine_name, theirs_name))
            if shared and enough and len(shared) > len(best):
                best = shared
    return sorted(best)
