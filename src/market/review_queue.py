"""The review queue of the identity links, read-only (#980): the players of the external sources (FBCYL, FIBA and NCAA, #1338) whose link the automatic rules did not decide (``status`` ``review``), each with its candidates in FEB
and the words they share. ``talent-data`` publishes it as ``review`` so the staff can see what waits; nothing here links or decides (the decisions are ``decisions/links.json``, #1027).

``review_queue(links, rows)`` is pure: ``links`` is ``{source: links/<source>.json document}`` and ``rows`` the published rows. A FEB person is written as in his latest row (season, then team);
a candidate whose person has no published row keeps its id and says no name. ``read_review_links`` reads the documents of the archive (a missing one is nobody, not an error).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

FORMAT = 1
SOURCES = ("fbcyl", "fiba", "ncaa")


def _people(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """``{feb person id: name, birth, team, season}`` of the latest row of each FEB person (the latest season, then the team with the greater id)."""
    latest: Dict[str, Any] = {}
    for row in rows:
        person = str(row.get("person_id") or "")
        if not person.startswith("feb:"):
            continue
        key = (str(row.get("season") or ""), str(row.get("team_id") or ""))
        if person not in latest or key > latest[person][0]:
            latest[person] = (key, row)
    return {person: {"name": row.get("full_name") or row.get("name"), "birth": row.get("birth"), "team": row.get("team_name"), "season": row.get("season")}
            for person, (_, row) in latest.items()}


def _candidate(candidate: Mapping[str, Any], people: Mapping[str, Dict[str, Any]]) -> Dict[str, Any]:
    known = people.get(str(candidate["feb"]), {"name": None, "birth": None, "team": None, "season": None})
    aliases = sorted(str(a) for a in candidate.get("aliases") or [])           # the other FEB ids of the same person (#1370): the staff acknowledges them in its decision
    return {"feb": candidate["feb"], **known, "shared": list(candidate.get("shared") or []), **({"aliases": aliases} if aliases else {})}


def _item(link: Mapping[str, Any], people: Mapping[str, Dict[str, Any]]) -> Dict[str, Any]:
    return {"external": str(link["external"]), "name": link.get("name"), "birth": link.get("birth"), "clubs": list(link.get("clubs") or []), "method": link.get("method"),
            "candidates": [_candidate(c, people) for c in link.get("candidates") or []]}


def review_queue(links: Mapping[str, Mapping[str, Any]], rows: Iterable[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The queue of every source that has a review, in the order of ``SOURCES`` and of the external ids; ``None`` when nothing waits (nothing to publish)."""
    people = _people(rows)
    sources: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for source in SOURCES:
        # a review with no candidates is decided: the staff rejected them all (``link_decisions``; the linkers never write one), so nobody is waiting for it (#1399)
        pending = [l for l in (links.get(source) or {}).get("links") or [] if l.get("status") == "review" and l.get("candidates")]
        if pending:
            sources[source] = {"items": [_item(l, people) for l in sorted(pending, key=lambda l: str(l["external"]))]}
    return {"format": FORMAT, "sources": sources} if sources else None


def read_review_links(root: Any) -> Dict[str, Dict[str, Any]]:
    """``{source: links/<source>.json}`` of the archive at ``root`` for the sources that have the file; a file that cannot be read raises."""
    out: Dict[str, Dict[str, Any]] = {}
    for source in SOURCES:
        path = Path(root) / "links" / f"{source}.json"
        if path.is_file():
            out[source] = json.loads(path.read_text(encoding="utf-8"))
    return out
