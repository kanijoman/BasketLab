"""The link of the players of an external source to the person of FEB (#885, D1; the D3c of #887).

A player of FIBA (and, later, of any source that carries a date of birth) is linked to a person of the FEB rosters when they have **the same date of birth AND at least two words of the name in common** (``MIN_SHARED``;
particles such as ``de la`` do not count) and there is a single candidate. The date alone corroborates nothing: measured on the real data 80 % of the foreigners share one with somebody in FEB by chance
(docs/evaluaciones/2026-11-18_enlace-fiba-feb.md), which is why ScoutingFEB's identity by name and FEB's by date are both refused here. Decided 18/11/2026:

* ``linked``: one person with the same birth and >= 2 words in common;
* ``review``: several persons fit, or the only fit has one word in common (the staff decides in the review queue, #895 onwards);
* nothing: a date of birth without a name in common never links.

Pure functions, no I/O. A person is its ``person_id`` (FEB rewrites the roster of every season: the same id in two rosters is one candidate) and the answer does not depend on the order of the inputs.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Set

from src.market.link_names import PARTICLES, identifying_words
from src.utils.text import plain_words

MIN_SHARED = 2
METHOD = "birth+name"
_MAX_CANDIDATES = 5
_EXTERNAL_FIELDS = ("name", "birth", "full_name")


def external_players(docs: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The players with minutes of canonical documents with a bio (``birth``), once each, sorted by id: ``{id, name, birth, nationality}`` and, where the source has it, ``full_name`` (ACB shows the name a player
    is known by and says the one of his papers, which is how FEB writes him: the link has the words of both, #886)."""
    seen: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        for team in (doc.get("BOXSCORE") or {}).get("TEAM") or []:
            for player in team.get("PLAYER") or []:
                if player.get("birth") and player.get("name") and str(player.get("min") or "0") not in ("0", ""):
                    entry = seen.setdefault(str(player.get("id")), {"nationality": player.get("nationality"), **{f: Counter() for f in _EXTERNAL_FIELDS}})
                    for field in _EXTERNAL_FIELDS:
                        if player.get(field):
                            entry[field][player[field]] += 1
    out = []
    for pid in sorted(seen):
        # the most said value, a tie to the smallest: a birth corrected in a later game wins and the order of the games does not matter
        row = {f: sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))[0][0] for f, c in seen[pid].items() if f in _EXTERNAL_FIELDS and c}
        out.append({"id": pid, "name": row["name"], "birth": row["birth"], "nationality": seen[pid]["nationality"], **({"full_name": row["full_name"]} if "full_name" in row else {})})
    return out


def _persons_by_birth(rows: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Set[str]]]:
    """``{birth: {person_id: words of every name the person has been written with}}``."""
    out: Dict[str, Dict[str, Set[str]]] = {}
    for row in rows:
        if row.get("birth") and row.get("person_id"):
            out.setdefault(str(row["birth"]), {}).setdefault(str(row["person_id"]), set()).update(identifying_words(row.get("name")))
    return out


def _names_by_person(rows: Iterable[Dict[str, Any]]) -> Dict[str, Set[str]]:
    """``{person_id: every name the person has been written with}`` (the words alone lose which one is the given name)."""
    out: Dict[str, Set[str]] = {}
    for row in rows:
        if row.get("birth") and row.get("person_id") and row.get("name"):
            out.setdefault(str(row["person_id"]), set()).add(str(row["name"]))
    return out


def _given_initials(name: Any, shared: Set[str]) -> Set[str]:
    """The initials of the words of a name that are not the shared surnames (initials such as ``M.`` count): what is left is the given name."""
    return {w[0] for w in plain_words(name) if w not in shared and w not in PARTICLES}


def _given_name_agrees(player_names: Iterable[Any], person_names: Iterable[str], shared: Iterable[str]) -> bool:
    """The surnames do not tell sisters apart (#1126): some name of the player and some of the person must have a given name (or an initial) in common; a name with none left cannot contradict."""
    common = set(shared)
    mine = [_given_initials(n, common) for n in player_names if n]
    theirs = [_given_initials(n, common) for n in person_names]
    return any(not a or not b or a & b for a in mine for b in theirs)


def link_players(feb_rows: Iterable[Dict[str, Any]], players: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The links of ``players`` to the persons of ``feb_rows`` (the roster rows of FEB: ``person_id``, ``name``, ``birth``), sorted by external id. A player with no candidate is not in the answer."""
    feb_rows = list(feb_rows)
    by_birth, names = _persons_by_birth(feb_rows), _names_by_person(feb_rows)
    links: List[Dict[str, Any]] = []
    for player in sorted(players, key=lambda p: str(p["id"])):
        words = identifying_words(player.get("name")) | identifying_words(player.get("full_name"))
        fits = []
        for person, theirs in sorted(by_birth.get(str(player.get("birth")), {}).items()):
            shared = sorted(words & theirs)
            if shared:
                fit = {"feb": person, "shared": shared}
                if len(shared) >= MIN_SHARED and not _given_name_agrees([player.get("name"), player.get("full_name")], names.get(person, ()), shared):
                    fit["reason"] = "given_name"
                fits.append(fit)
        strong = [f for f in fits if len(f["shared"]) >= MIN_SHARED and "reason" not in f]
        base = {"external": str(player["id"]), "method": METHOD, "birth": str(player["birth"])}
        if len(strong) == 1:
            links.append({**base, "status": "linked", "feb": strong[0]["feb"], "shared": strong[0]["shared"], "name": player.get("name")})     # the name stays: a rejection sends it to the queue (#980)
        elif fits:
            links.append({**base, "status": "review", "feb": None, "shared": [], "name": player.get("name"), "candidates": sorted(fits, key=lambda f: (-len(f["shared"]), f["feb"]))[:_MAX_CANDIDATES]})
    return links
