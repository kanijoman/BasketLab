"""What everybody says when two names agree (#1408), for the players a source gives no date of birth of: which clubs go together and how many strangers would have a name by chance. Pure functions.

Measured on the archive (docs/evaluaciones/2026-12-24_identidades.md): with ``MIN_SHARED_PERSONS`` in common, none of the 266 players whose two clubs are written with other words was another person (with one, 2 of
31). A unique pair of surnames below ``MAX_STRANGERS`` finds 41 persons where shuffled names find one; above it, as many as the shuffled names do.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Set, Tuple

from src.market.feb_persons import Persons
from src.market.link_clubs import club_kind, club_words
from src.market.link_names import identifying_words, name_key

MIN_SHARED_PERSONS = 2
MAX_STRANGERS = 0.02

PartnerClubs = Dict[Tuple[str, str], Set[str]]


class NameCounts(NamedTuple):
    """How many persons of FEB have each initial and each surname (of their last two)."""

    initials: Mapping[str, int]
    surnames: Mapping[str, int]


def count_names(persons: Persons) -> NameCounts:
    """Each person counts once, however many ways her name is written."""
    initials: Counter = Counter()
    surnames: Counter = Counter()
    for data in persons.values():
        keys = [key for key in map(name_key, [*data["names"], *data["full_names"]]) if key]
        initials.update({key[0] for key in keys})
        surnames.update({surname for key in keys for surname in key[1][-2:]})
    return NameCounts(initials, surnames)


def strangers(names: Iterable[Any], counts: NameCounts) -> float:
    """How many OTHER persons of FEB would have the initial and the two surnames by chance, if surnames were dealt at random: the greatest of the ways the name is written. The person that has them does not count, so a
    surname nobody else has gives none."""
    total = sum(counts.surnames.values()) or 1

    def others(counted: Mapping[str, int], key: str) -> int:
        return max(counted.get(key, 0) - 1, 0)

    keys = [key for key in map(name_key, names) if key and len(key[1]) >= 2]
    return max((others(counts.initials, key[0]) * others(counts.surnames, key[1][-2]) / total * others(counts.surnames, key[1][-1]) / total for key in keys), default=0.0)


def _club(name: Any) -> str:
    """A club by the words that identify it, or by all of them when it has none (``CLUB BALONCESTO ESCUELA``), and by its kind (``C.D. LEON`` is not ``C.B. LEON``): without the letter of the team."""
    return " ".join([*sorted(club_words(name) or identifying_words(name)), "|", *sorted(club_kind(name))])


def partner_clubs(linked: Iterable[Tuple[Iterable[str], str, Iterable[str]]]) -> PartnerClubs:
    """The clubs that go together, ``{(club of the source, club of FEB): the persons of FEB that played in both}``, from the links already known: ``(clubs of the player, person of FEB, clubs of the person)``."""
    partners: PartnerClubs = {}
    for mine, person, theirs in linked:
        for pair in {(_club(a), _club(b)) for a in mine for b in theirs}:
            partners.setdefault(pair, set()).add(person)
    return partners


def clubs_together(mine: Iterable[str], person: str, theirs: Iterable[str], partners: PartnerClubs) -> List[str]:
    """``[club of the source, club of FEB]`` of the pair with most persons in common, not counting ``person`` herself; empty when no pair has ``MIN_SHARED_PERSONS``."""
    shared = {(a, b): len(partners.get((_club(a), _club(b)), set()) - {person}) for a in mine for b in theirs}
    best = min(shared, key=lambda pair: (-shared[pair], pair), default=None)
    return list(best) if best and shared[best] >= MIN_SHARED_PERSONS else []
