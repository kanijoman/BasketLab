"""Audit of the identity links (#1315, phase 1 of the business plan): what changed between two runs and which FEB ids are the same person.

A new homonym in the rosters can degrade a ``linked`` link to ``review`` and split a career in silence, and one person under two FEB ids (21 of the 27 repeated full names of the evaluation of 18/11/2026)
sends every FIBA or FBCYL link of that person to ``review``. ``link_changes`` compares two ``links/<source>.json`` documents, ``alias_groups`` finds the FEB ids with the same full name and date of birth that
never shared a box (``co_appearing``: two ids in one game are two people), and ``audit_report`` puts both, with what happened to the staff decisions (``link_decisions``), in one text with a fixed order and
no timestamp. Pure functions over the data the run already reads."""
from __future__ import annotations

import json
from itertools import combinations
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from src.utils.text import strip_accents

FORMAT = 1
ALERTS = ("degraded", "relinked", "disappeared")            # a link the club may have relied on stopped being what it was


def _state(link: Mapping[str, Any]) -> Dict[str, Any]:
    return {"status": link.get("status"), "feb": link.get("feb")}


def _change(before: Optional[Dict[str, Any]], after: Optional[Dict[str, Any]]) -> Optional[str]:
    if before is None:
        return "appeared"
    if after is None:
        return "disappeared" if before["status"] == "linked" else None
    if before == after:
        return None
    if before["status"] == "linked":
        return "degraded" if after["status"] != "linked" else "relinked"
    return "linked" if after["status"] == "linked" else None


def link_changes(previous: Optional[Mapping[str, Any]], current: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The links whose state changed between two ``links/<source>.json`` documents, by external id: ``degraded`` (linked to review), ``relinked`` (linked to another person), ``disappeared`` (a linked one
    is gone), ``linked`` (a review resolved) and ``appeared`` (new). Without a previous run there is nothing to compare: no changes, not a wall of new links."""
    if not previous or not previous.get("links"):
        return []
    before = {str(l["external"]): _state(l) for l in previous["links"]}
    after = {str(l["external"]): _state(l) for l in (current or {}).get("links", [])}
    out = []
    for external in sorted(set(before) | set(after)):
        kind = _change(before.get(external), after.get(external))
        if kind:
            out.append({"external": external, "change": kind, "before": before.get(external), "after": after.get(external)})
    return out


def _words(name: Any) -> Tuple[str, ...]:
    return tuple(sorted(w for w in strip_accents(str(name or "")).upper().replace("-", " ").split() if w))


def alias_groups(roster_rows: Iterable[Mapping[str, Any]], together: Iterable[frozenset] = ()) -> List[List[str]]:
    """The FEB person ids that are probably ONE person: the same full name (any order of the words, no accents) and date of birth in the roster rows under two or more ids. A group where two ids appear in
    the same game (``together``: pairs of ids from ``co_appearing``) are two people and is left out. Groups and members are sorted."""
    keys: Dict[Tuple[Tuple[str, ...], str], Set[str]] = {}
    for row in roster_rows:
        words, birth, person = _words(row.get("name")), row.get("birth"), row.get("person_id")
        if words and birth and person:
            keys.setdefault((words, str(birth)), set()).add(str(person))
    pairs = {frozenset(p) for p in together}
    groups = [sorted(ids) for ids in keys.values() if len(ids) > 1 and not any(frozenset(p) in pairs for p in combinations(sorted(ids), 2))]
    return sorted(groups)


def alias_map(groups: Iterable[Iterable[str]]) -> Dict[str, List[str]]:
    """``{FEB id: the other ids of the same person}`` of ``alias_groups``."""
    out: Dict[str, Set[str]] = {}
    for group in map(list, groups):
        for member in group:
            out.setdefault(member, set()).update(set(group) - {member})              # an id can be in two groups (spelled two ways in two seasons): it keeps the aliases of both
    return {member: sorted(others) for member, others in out.items()}


def co_appearing(games: Iterable[Mapping[str, Any]], ids: Iterable[str]) -> Set[frozenset]:
    """The pairs of ``ids`` (``feb:<idPlayer>``) that share the box of one game: they are two people."""
    wanted = set(ids)
    pairs: Set[frozenset] = set()
    if not wanted:
        return pairs
    for game in games:
        here = sorted({f"feb:{p['id']}" for team in (game.get("BOXSCORE") or {}).get("TEAM") or [] for p in team.get("PLAYER") or [] if p.get("id")} & wanted)
        pairs.update(frozenset(pair) for pair in combinations(here, 2))
    return pairs


def audit_report(source: str, changes: List[Dict[str, Any]], aliases: List[List[str]], decisions: Mapping[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """The audit of one run: ``alerts`` (how many changes are in ``ALERTS``), the changes, the alias groups and what happened to each staff decision (applied, orphans, invalidated)."""
    return {"format": FORMAT, "source": source, "alerts": sum(1 for c in changes if c["change"] in ALERTS), "changes": changes, "aliases": aliases, "decisions": dict(decisions)}


def dump_audit(report: Mapping[str, Any]) -> str:
    """The text of the audit: fixed order, no timestamp."""
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"
