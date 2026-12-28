"""The staff decisions and the audit of one ``run_identity_links.py`` run (#1315): the automatic links of a source go in, what ``links/<source>.json`` says (the links with the decisions of ``decisions/links.json``
applied, and those decisions as this run saw them, for the review queue) and the audit come out.

A person of FEB may have several ids (``links/feb.json``, #1407): the decisions count for the person, whatever id they were taken on. The candidates and the decisions say what the review queue cannot find by itself: the
other ids (``aliases``) and the ``name``, which for who is in no roster and has no minutes is only in the boxes (#1410). The previous run
is the ``links/<source>.json`` that is about to be replaced (none the first time, or in CI, where the file is not written back: then there are no changes, only decisions)."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, DefaultDict, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from src.market.external_bio import linked_persons, read_person_links
from src.market.identity_link_feb import SOURCE as FEB_SOURCE, link_feb
from src.market.link_audit import audit_report, link_changes
from src.market.link_decisions import apply_link_decisions
from src.market.person_ids import one_id, rows_with_one_id
from src.market.roster_store import ROSTERS, read_people, read_rosters, unlisted

Decisions = Iterable[Mapping[str, Any]]
Run = Tuple[Dict[str, Any], Dict[str, Any]]


def _known_feb(links: Iterable[Mapping[str, Any]], rosters: Iterable[Mapping[str, Any]]) -> set:
    known = {str(r["person_id"]) for r in rosters if r.get("person_id")}
    for link in links:
        known.update(x for x in [link.get("feb"), *[c.get("feb") for c in link.get("candidates") or []]] if x)
    return known


def _of_the_person(decisions: Decisions, ids: Mapping[str, str]) -> List[Dict[str, Any]]:
    """The decisions with the id that stays of their person. Two on two ids of one person are one: the one taken on the id that stays or, without it, on the first id."""
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for decision in sorted(decisions, key=lambda d: (d["external"], d["feb"] in ids, d["feb"])):
        person = one_id(decision["feb"], ids)
        out.setdefault((decision["external"], person), {**decision, "feb": person})
    return list(out.values())


def _facts(ids: Mapping[str, str], names: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """``{id of FEB: {name, aliases}}``: his name and the other ids of his person (#1370), each one only if there is. Of the ids that do not stay too: a decision on two ids of FEB keeps the ones it was taken on."""
    facts: Dict[str, Dict[str, Any]] = {pid: {"name": name} for pid, name in names.items()}
    people: DefaultDict[str, Set[str]] = defaultdict(set)
    for pid, person in ids.items():
        people[person] |= {pid, person}
    for group in people.values():
        for pid in group:
            facts.setdefault(pid, {})["aliases"] = sorted(group - {pid})
    return facts


def _with_facts(links: List[Dict[str, Any]], facts: Mapping[str, Mapping[str, Any]]) -> List[Dict[str, Any]]:
    return [{**link, "candidates": [{**c, **facts.get(c["feb"], {})} for c in link["candidates"]]} if link.get("candidates") else link for link in links]


def _seen(decisions: Decisions, facts: Mapping[str, Mapping[str, Any]], orphans: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The decisions of the staff as this run saw them (#1400): each with the facts of its person and ``orphan`` when the player or the person is no longer there to apply it to. Without the reason and the author, which
    nobody reads here."""
    gone = {(who["external"], who["feb"]) for who in orphans}
    return [{"external": d["external"], "feb": d["feb"], "status": d["status"], **facts.get(d["feb"], {}), **({"orphan": True} if (d["external"], d["feb"]) in gone else {})} for d in decisions]


def _previous(root: Path, source: str) -> Any:
    path = root / "links" / f"{source}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def settle(root: Path, source: str, links: List[Dict[str, Any]], decisions: Decisions, names: Optional[Mapping[str, str]] = None) -> Run:
    """``(document, audit report)``: ``document`` is what ``links/<source>.json`` says, the ``links`` with the ``decisions`` of the staff on the source on top and, when there are any, those decisions (``_seen``).
    ``names``: the ones of the persons of FEB the rule saw (``feb_persons.written_names``)."""
    ids = read_person_links(root, FEB_SOURCE)
    facts = _facts(ids, names or {})
    of_the_person = _of_the_person(decisions, ids)
    known = _known_feb(links, rows_with_one_id(read_people(root), ids)) | set(names or {})
    settled, outcome = apply_link_decisions(links, of_the_person, source, known)
    document = {"links": _with_facts(settled, facts), **({"decisions": _seen(of_the_person, facts, outcome["orphans"])} if of_the_person else {})}
    return document, audit_report(source, link_changes(_previous(root, source), document), outcome)


def settle_feb(root: Path, games: Iterable[Mapping[str, Any]], decisions: Decisions) -> Run:
    """The same of the ids of FEB that are one person (#1407). Here a decision is a proof of the rule, not a correction of its answer: an orphan is a ``linked`` with an id that nothing says."""
    decided, rosters = list(decisions), read_rosters(root / ROSTERS)
    links = link_feb(games, rosters, decided, unlisted(root, rosters))
    ids = linked_persons({"links": links})
    outcome: Dict[str, List[Dict[str, Any]]] = {"applied": [], "orphans": []}
    for d in decided:
        together = one_id(d["external"], ids) == one_id(d["feb"], ids)
        outcome["applied" if together == (d["status"] == "linked") else "orphans"].append({"external": d["external"], "feb": d["feb"], "status": d["status"]})
    facts = _facts(ids, {link["external"]: link["name"] for link in links if link["name"]})                              # who stays has rows with the name; the others are only here
    document = {"links": links, **({"decisions": _seen(decided, facts, outcome["orphans"])} if decided else {})}
    return document, audit_report(FEB_SOURCE, link_changes(_previous(root, FEB_SOURCE), document), outcome)
