"""What the identity links compare of a name (#885, #978): the words that identify a person, the key that the two ways FEB and FBCYL write a player have in common, and the full name when it is written. Pure functions."""
from __future__ import annotations

import re
from typing import Any, Iterable, List, Optional, Set, Tuple

from src.utils.text import plain_words

PARTICLES = frozenset({"DE", "DEL", "LA", "LAS", "LOS", "EL", "Y", "I", "DA", "DO", "DOS", "DAS", "DI", "VAN", "VON", "DER", "LE", "AL", "BEN", "BIN"})

NameKey = Tuple[str, Tuple[str, ...]]


def identifying_words(name: Any) -> Set[str]:
    """The words of a name that identify a person: without accents, upper case, signs as spaces, no initials and no particles."""
    return {w for w in plain_words(name) if len(w) > 1 and w not in PARTICLES}


def _written(name: Any) -> List[str]:
    """The words of a person's name without the marks FBCYL writes before it in brackets (``(REF)``, ``(JUN)``)."""
    return plain_words(re.sub(r"\([^)]*\)", " ", str(name or "")))


def name_key(name: Any) -> Optional[NameKey]:
    """``(initial, surnames)`` of ``V. IBAÑEZ BARREIRO`` or ``VIRGINIA IBAÑEZ BARREIRO`` (the two ways the leagues write a player), the same for both: the first word is the given name (its initial is kept) and the rest
    are the surnames, in their order (both federations write them the same way) and without particles. ``None`` with fewer than two words."""
    words = _written(name)
    if len(words) < 2:
        return None
    surnames = tuple(w for w in words[1:] if len(w) > 1 and w not in PARTICLES)
    return (words[0][0], surnames) if surnames else None


def surname_pairs(names: Iterable[Any]) -> Set[Tuple[str, str]]:
    """The last two surnames of every name that has at least two (a compound given name, ``MARIA INES FERNANDEZ COTRINA``, is ``FERNANDEZ COTRINA``): a single surname is not a pair."""
    return {key[1][-2:] for key in map(name_key, names) if key and len(key[1]) >= 2}


def full_name(name: Any) -> Optional[Tuple[str, ...]]:
    """The full name (given names and surnames, no particles) of a name written in full; ``None`` for ``V. SURNAME``."""
    words = _written(name)
    return tuple(w for w in words if w not in PARTICLES) if len(words) >= 2 and len(words[0]) > 1 else None
