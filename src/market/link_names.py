"""What the identity links compare of a name (#885, #978): the words that identify a person, the key that the two ways FEB and FBCYL write a player have in common, and the full name when it is written. Pure functions."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Iterable, List, Optional, Set, Tuple

from src.utils.text import plain_words

PARTICLES = frozenset({"DE", "DEL", "LA", "LAS", "LOS", "EL", "Y", "I", "DA", "DO", "DOS", "DAS", "DI", "VAN", "VON", "DER", "LE", "AL", "BEN", "BIN"})

NameKey = Tuple[str, Tuple[str, ...]]


def identifying_words(name: Any) -> Set[str]:
    """The words of a name that identify a person: without accents, upper case, signs as spaces, no initials and no particles."""
    return {w for w in plain_words(name) if len(w) > 1 and w not in PARTICLES}


def name_words(name: Any) -> List[str]:
    """The words of a name in their order, initials too, without particles: the first one is the given name in every source."""
    return [w for w in plain_words(name) if w not in PARTICLES]


def similarity(a: str, b: str) -> float:
    """How alike two words of a name are, 0 to 1: the same letters in the same order. A short form, the first letters of the other (three or more: ``VLAD``, ``VLADYSLAV``; not ``ANA`` in ``DIANA``), is the same name, and an
    initial says nothing."""
    short, long_ = sorted((a, b), key=len)
    if len(short) < 2:
        return 0.0
    return 1.0 if len(short) >= 3 and long_.startswith(short) else SequenceMatcher(None, a, b).ratio()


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


def holds_key(full: NameKey, key: NameKey) -> bool:
    """Whether ``key`` says nothing that ``full`` does not: the same initial, and its words in a row in the other. The boxes of FEB leave out what its rosters write, the second given name (``G. PRUEBA UNO``,
    ``GABRIEL ALBERTO PRUEBA UNO``) or the second surname (``G. PRUEBA``)."""
    words, size = full[1], len(key[1])
    return full[0] == key[0] and any(words[i:i + size] == key[1] for i in range(len(words) - size + 1))


def fits_key(a: NameKey, b: NameKey) -> bool:
    """Whether the two keys may be of one person: one of them is the other, whole or with words left out. It says nothing of a third one: ``G. PRUEBA`` fits ``GABRIEL PRUEBA UNO`` and ``G. PRUEBA DOS``, two people."""
    return holds_key(a, b) or holds_key(b, a)


def complete_keys(keys: Iterable[NameKey]) -> Set[NameKey]:
    """The keys of one person without the ones that another of them holds: what is known of the name."""
    known = set(keys)
    return {key for key in known if not any(other != key and holds_key(other, key) for other in known)}


def surname_pairs(names: Iterable[Any]) -> Set[Tuple[str, str]]:
    """The last two surnames of every name that has at least two (a compound given name, ``MARIA INES FERNANDEZ COTRINA``, is ``FERNANDEZ COTRINA``): a single surname is not a pair."""
    return {key[1][-2:] for key in map(name_key, names) if key and len(key[1]) >= 2}


def full_name(name: Any) -> Optional[Tuple[str, ...]]:
    """The full name (given names and surnames, no particles) of a name written in full; ``None`` for ``V. SURNAME``."""
    words = _written(name)
    return tuple(w for w in words if w not in PARTICLES) if len(words) >= 2 and len(words[0]) > 1 else None


def _same_given_name(a: Tuple[str, ...], b: Tuple[str, ...]) -> bool:
    """Whether the first name of one is among the given names of the other: what is left of each full name without the end that both have in common (the surnames, compound ones too)."""
    i, j = len(a), len(b)
    while i > 1 and j > 1 and a[i - 1] == b[j - 1]:
        i, j = i - 1, j - 1
    return a[0] in b[:j] or b[0] in a[:i]


def another_given_name(mine: Iterable[Any], theirs: Iterable[Any]) -> bool:
    """Whether the names written in full say two different given names (#1404): brothers have the same initial, surnames and club. A compound name that one of the two shortens agrees, and a name with only the initial
    or an abbreviation (``Mª``) says nothing."""
    a, b = ([full for full in map(full_name, names) if full and len(full[0]) > 2] for names in (mine, theirs))
    return bool(a and b) and not any(_same_given_name(x, y) for x in a for y in b)
