"""The link of the players of an external source to the person of FEB (#885, D1; the D3c of #887).

A player of FIBA or ACB (any source that carries a date of birth) is linked to a person of the FEB rosters when they have **the same date of birth AND the same name** and nobody else has more of it. The date alone
corroborates nothing: measured on the real data 80 % of the foreigners share one with somebody in FEB by chance (docs/evaluaciones/2026-11-18_enlace-fiba-feb.md), which is why ScoutingFEB's identity by name and FEB's
by date are both refused here. With the same date (18/11/2026 and #1409, docs/evaluaciones/2026-12-24_identidades.md):

* ``linked``: >= 2 words of the name in common (``MIN_SHARED``; particles such as ``de la`` do not count) and no other given name (twins); or one word, the same country and the rest of the name alike: the surname and a
  form of the given name (``Vlad``, ``Vladyslav``), or the given name and the surname in another spelling;
* ``review``, each candidate with its ``reason``, what is missing: another ``given_name``, only ``one_word`` in common, or two persons that fit. Without anybody to link, also who has the name and the country and a
  ``birth`` with a slip. A link keeps the ones that were not him as its ``candidates``, for whoever rejects it (#1418);
* nothing: no word in common, or one with another country, which comes out just as often with the wrong dates (unless the rest of the name resembles).

Pure functions, no I/O. A person is its ``person_id`` (FEB rewrites the roster of every season: the same id in two rosters is one candidate) and the answer does not depend on the order of the inputs.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from src.market.countries import known_country
from src.market.link_names import identifying_words, name_words, similarity

MIN_SHARED = 2
ALIKE, RESEMBLES = 0.8, 0.6           # ``similarity`` of the rest of the name with one word in common: the same person; enough to ask although the country is another
METHOD = "birth+name"
_MAX_CANDIDATES = 5
_EXTERNAL_FIELDS = ("name", "birth", "full_name")

Roster = Dict[str, Dict[str, Set[str]]]


def external_players(docs: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The players with minutes of canonical documents with a bio (``birth``), once each, sorted by id: ``{id, name, birth, nationalities}`` (every country a game says) and, where the source has it, ``full_name`` (ACB
    shows the name a player is known by and says the one of his papers, which is how FEB writes him: the link has the words of both, #886)."""
    seen: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        for team in (doc.get("BOXSCORE") or {}).get("TEAM") or []:
            for player in team.get("PLAYER") or []:
                if player.get("birth") and player.get("name") and str(player.get("min") or "0") not in ("0", ""):
                    entry = seen.setdefault(str(player.get("id")), {"nationalities": set(), **{f: Counter() for f in _EXTERNAL_FIELDS}})
                    entry["nationalities"].update({player.get("nationality")} - {None, ""})
                    for field in _EXTERNAL_FIELDS:
                        if player.get(field):
                            entry[field][player[field]] += 1
    out = []
    for pid in sorted(seen):
        # the most said value, a tie to the smallest: a birth corrected in a later game wins and the order of the games does not matter
        row = {f: sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))[0][0] for f, c in seen[pid].items() if f in _EXTERNAL_FIELDS and c}
        out.append({"id": pid, "name": row["name"], "birth": row["birth"], "nationalities": sorted(seen[pid]["nationalities"]), **({"full_name": row["full_name"]} if "full_name" in row else {})})
    return out


def _roster(rows: Iterable[Dict[str, Any]]) -> Roster:
    """``{person_id: {names, births, countries}}`` of the roster rows of FEB with a date of birth: every way each one is written in them."""
    out: Roster = {}
    for row in rows:
        if row.get("birth") and row.get("person_id"):
            person = out.setdefault(str(row["person_id"]), {"names": set(), "births": set(), "countries": set()})
            for key, value in (("names", row.get("name")), ("births", str(row["birth"])), ("countries", known_country(row.get("nationality")))):
                if value:
                    person[key].add(value)
    return out


def _names(player: Mapping[str, Any]) -> List[str]:
    return [name for name in (player.get("name"), player.get("full_name")) if name]


def _shared(player: Mapping[str, Any], person: Mapping[str, Set[str]]) -> List[str]:
    """The words that any name of one and any name of the other have in common."""
    mine, theirs = (set().union(*map(identifying_words, names)) for names in (_names(player), person["names"]))
    return sorted(mine & theirs)


def _given_name_agrees(player: Mapping[str, Any], person: Mapping[str, Set[str]], shared: Iterable[str]) -> bool:
    """The surnames do not tell twins apart (#1126): without the shared words, some name of the player and some of the person must have a word in common, a form of it or, when one of the two only writes the initial, the
    initial (#1409); a name with none left cannot contradict."""
    def same(a: str, b: str) -> bool:
        return a[0] == b[0] if 1 in (len(a), len(b)) else similarity(a, b) >= ALIKE

    mine, theirs = ([[w for w in name_words(name) if w not in shared] for name in names] for names in (_names(player), person["names"]))
    return any(not a or not b or any(same(x, y) for x in a for y in b) for a in mine for b in theirs)


def _likeness(mine: List[str], theirs: List[str], word: str) -> float:
    """How alike the rest of two names is, with one ``word`` in common: the given names if it is a surname of both, the surnames if it is the given name of both, and nothing if it is one thing in each. A given name is
    the same or another one (``MARIA`` and ``CARLA`` resemble); a surname may only resemble, from one alphabet to another."""
    if word not in mine or word not in theirs or (mine[0] == word) != (theirs[0] == word):
        return 0.0
    if mine[0] != word:
        return 1.0 if similarity(mine[0], theirs[0]) >= ALIKE else 0.0
    return max((similarity(a, b) for a in mine[1:] for b in theirs[1:]), default=0.0)


def _same_country(player: Mapping[str, Any], person: Mapping[str, Set[str]]) -> Optional[bool]:
    """``None`` when one of the two has no country the table knows."""
    mine = {known_country(c) for c in player.get("nationalities") or ()} - {None}
    return bool(mine & person["countries"]) if mine and person["countries"] else None


def _born_that_day(player: Mapping[str, Any], pid: str, person: Mapping[str, Set[str]]) -> Optional[Dict[str, Any]]:
    """Who has the date of birth of the player as his candidate: the words they share and, if it is not enough to link them, the ``reason``; ``None`` when only the date is the same."""
    shared = _shared(player, person)
    fit = {"feb": pid, "shared": shared}
    if len(shared) >= MIN_SHARED:
        return fit if _given_name_agrees(player, person, shared) else {**fit, "reason": "given_name"}
    if not shared:
        return None
    likeness, country = max(_likeness(name_words(a), name_words(b), shared[0]) for a in _names(player) for b in person["names"]), _same_country(player, person)
    if country and likeness >= ALIKE:
        return fit
    return None if country is False and likeness < RESEMBLES else {**fit, "reason": "one_word"}


def _is_slip(a: str, b: str) -> bool:
    """Whether two dates (``yyyy-mm-dd``) differ in one part, or only in which one is the day and which the month."""
    x, y = a.split("-"), b.split("-")
    return sum(i != j for i, j in zip(x, y)) == 1 or (a != b and x == [y[0], *y[:0:-1]])


def _born_another_day(player: Mapping[str, Any], roster: Roster, by_word: Mapping[str, Set[str]]) -> List[Dict[str, Any]]:
    """Who has the name and the country of the player and a date of birth with a slip (#1409): never enough to link."""
    words = Counter(pid for word in set().union(*map(identifying_words, _names(player))) for pid in by_word.get(word, ()))
    found = []
    for pid in sorted(pid for pid, count in words.items() if count >= MIN_SHARED):
        person, shared = roster[pid], _shared(player, roster[pid])
        if any(_is_slip(str(player["birth"]), birth) for birth in person["births"]) and _same_country(player, person) and _given_name_agrees(player, person, shared):
            found.append({"feb": pid, "shared": shared, "reason": "birth"})
    return found


def link_players(feb_rows: Iterable[Dict[str, Any]], players: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The links of ``players`` to the persons of ``feb_rows`` (the roster rows of FEB: ``person_id``, ``name``, ``birth``, ``nationality``), sorted by external id. A player with no candidate is not in the answer."""
    roster = _roster(feb_rows)
    by_birth: Dict[str, Set[str]] = {}
    by_word: Dict[str, Set[str]] = {}
    for pid, person in roster.items():
        for index, keys in ((by_birth, person["births"]), (by_word, set().union(*map(identifying_words, person["names"])))):
            for key in keys:
                index.setdefault(key, set()).add(pid)
    links: List[Dict[str, Any]] = []
    for player in sorted(players, key=lambda p: str(p["id"])):
        fits = [fit for pid in sorted(by_birth.get(str(player["birth"]), ())) if (fit := _born_that_day(player, pid, roster[pid]))]
        sure = [fit for fit in fits if "reason" not in fit]
        best = [fit for fit in sure if len(fit["shared"]) == max(len(f["shared"]) for f in sure)]
        him = best[0] if len(best) == 1 else None
        base = {"external": str(player["id"]), "method": METHOD, "birth": str(player["birth"]), "name": player.get("name")}     # the name stays: a rejection sends it to the queue (#980)
        others = [fit for fit in fits if fit is not him] + (_born_another_day(player, roster, by_word) if not sure else [])
        candidates = {"candidates": sorted(others, key=lambda f: (-len(f["shared"]), f["feb"]))[:_MAX_CANDIDATES]} if others else {}
        if him:
            links.append({**base, "status": "linked", "feb": him["feb"], "shared": him["shared"], **candidates})
        elif others:
            links.append({**base, "status": "review", "feb": None, "shared": [], **candidates})
    return links
