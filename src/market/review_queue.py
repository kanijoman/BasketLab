"""The review queue of the identity links, read-only (#980): the players of the external sources (#1338) whose link the automatic rules did not decide (``status`` ``review``), each with its candidates in FEB, and what
the staff needs to decide: the words they share, the birth, and where each one played (#1401). ``talent-data`` publishes it as ``review``; nothing here links or decides (the decisions are ``decisions/links.json``,
taken on the page of the queue or, of a link that is published, on the profile of the person: ``person_links``, #1413). The source ``feb`` has no player that waits: its rule joins two ids or it does not (#1407).

``review_queue(links, rows, roster)`` is pure: ``links`` is ``{source: links/<source>.json document}``, with its ``links`` and, when the staff decided some, its ``decisions`` (``link_run.settle``); ``rows`` the
published rows with their season and competition (``publish.review_document``) and ``roster`` the rows of the FEB rosters. A source has its ``items`` (the players that wait) and, when the staff decided some, its
``decided`` ones: the same shape with the persons of the decisions as candidates, so a decision can be undone after it left the queue (#1400). ``read_review_links`` reads the documents of the archive (a missing one is
nobody, not an error).
"""
from __future__ import annotations

import json
from operator import itemgetter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

FORMAT = 2
SOURCES = ("fbcyl", "fiba", "acb", "ncaa", "feb")
FEB = "feb:"

Keyed = List[Tuple[Tuple[str, ...], Mapping[str, Any]]]


def _facts(mine: Keyed, trail: Iterable[Tuple[Any, Any, Any]]) -> Dict[str, Any]:
    latest = mine[0][1]
    return {"name": latest.get("full_name") or latest.get("name"), "birth": latest.get("birth"),
            "trail": [{"season": season, "team": team, "competition": competition} for season, team, competition in dict.fromkeys(trail)]}


def people_of(rows: Iterable[Mapping[str, Any]], roster: Iterable[Mapping[str, Any]], wanted: Set[str]) -> Dict[str, Dict[str, Any]]:
    """``{person id: name, birth, trail}`` of the persons of ``wanted``, written as in their latest row (the latest season, then the team with the greater id); ``trail`` is where each one played, the latest first.
    Who is on a FEB roster and has no published row (he never played) has the name and the birth of the roster and a trail with no competition."""
    played: Dict[str, Keyed] = {}
    benched: Dict[str, Keyed] = {}
    teams: Dict[Tuple[str, str], Any] = {}                          # the rosters say the id of the team, not its name
    labels: Dict[str, Any] = {}
    for row in rows:
        person, season, team = (str(row.get(k) or "") for k in ("person_id", "season", "team_id"))
        if person.startswith(FEB):
            teams[(season, team)], labels[season] = _team(row), row.get("season_label")
        if person in wanted:
            played.setdefault(person, []).append(((season, team, str(row.get("competition") or "")), row))
    for row in roster:
        person, season, team = (str(row.get(k) or "") for k in ("person_id", "season", "team_id"))
        if person in wanted and person not in played:
            benched.setdefault(person, []).append(((season, team), row))
    for mine in (*played.values(), *benched.values()):
        mine.sort(key=itemgetter(0), reverse=True)
    return {**{person: _facts(mine, ((row.get("season_label") or key[0], _team(row), row.get("competition")) for key, row in mine)) for person, mine in played.items()},
            **{person: _facts(mine, ((labels.get(key[0]) or key[0], teams.get((key[0], key[1])), None) for key, _ in mine)) for person, mine in benched.items()}}


def _team(row: Mapping[str, Any]) -> Optional[str]:
    return str(row.get("team_name") or "").strip() or None


def _waiting(block: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    """The links to decide. A review with no candidates is decided: the staff rejected them all (``link_decisions``; the linkers never write one), so nobody is waiting for it (#1399). The candidates of a link are not
    asked about: they are there for whoever rejects it (#1418)."""
    return [link for link in block.get("links") or [] if link.get("status") == "review" and link.get("candidates")]


def _decided(block: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The players the staff decided on, with the persons of the decisions as candidates: with the ids each one has today and whether the decision is an ``orphan``, which say if the pipeline still applies it. A player no
    rule finds a candidate for is not in the links, and his decision has to be here all the same, or nobody could undo it."""
    links = {str(link["external"]): link for link in block.get("links") or []}
    people: Dict[str, List[Dict[str, Any]]] = {}
    for decision in block.get("decisions") or []:
        people.setdefault(decision["external"], []).append({k: decision[k] for k in ("feb", "name", "aliases", "orphan") if k in decision})
    return [{**links.get(external, {"external": external}), "candidates": candidates} for external, candidates in people.items()]


def player_of(link: Mapping[str, Any], people: Mapping[str, Dict[str, Any]]) -> Dict[str, Any]:
    """The player of a link. Never with the birth of his rows: a linked player has there the one of his FEB person, and here it would pass for a proof."""
    external = str(link["external"])
    played = people.get(external, {})
    return {"external": external, "name": link.get("name") or played.get("name"), "birth": link.get("birth"), "clubs": list(link.get("clubs") or []), "method": link.get("method"), "trail": played.get("trail", [])}


def _item(link: Mapping[str, Any], people: Mapping[str, Dict[str, Any]], linked: Mapping[str, List[Tuple[str, str]]]) -> Dict[str, Any]:
    external = str(link["external"])

    def candidate(entry: Mapping[str, Any]) -> Dict[str, Any]:
        feb = str(entry["feb"])
        aliases = sorted(str(a) for a in entry.get("aliases") or [] if str(a) != external)      # the other FEB ids of the same person (#1370): the staff acknowledges them in its decision
        others = sorted(name for other, name in linked.get(feb, []) if other != external)
        return {"feb": feb, **people.get(feb, {"name": entry.get("name"), "birth": None, "trail": []}), **({"shared": list(entry["shared"] or [])} if "shared" in entry else {}),
                **({"aliases": aliases} if aliases else {}), **({"orphan": True} if entry.get("orphan") else {}), **({"taken_by": others} if others else {})}

    return {**player_of(link, people), "candidates": [candidate(c) for c in link["candidates"]]}


def review_queue(links: Mapping[str, Mapping[str, Any]], rows: Iterable[Mapping[str, Any]], roster: Iterable[Mapping[str, Any]] = ()) -> Optional[Dict[str, Any]]:
    """The queue of every source with a player that waits or that the staff decided, in the order of ``SOURCES`` and of the external ids; ``None`` when there is nothing to publish."""
    blocks = {source: {"items": _waiting(links.get(source) or {}), "decided": _decided(links.get(source) or {})} for source in SOURCES}
    shown = [link for block in blocks.values() for group in block.values() for link in group]
    if not shown:
        return None
    people = people_of(rows, roster, {str(link["external"]) for link in shown} | {str(c["feb"]) for link in shown for c in link["candidates"]})
    sources: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for source, block in blocks.items():
        linked: Dict[str, List[Tuple[str, str]]] = {}
        for link in (links.get(source) or {}).get("links") or []:
            if link.get("status") == "linked" and source != "feb":                                  # another id of FEB is not another player
                linked.setdefault(str(link["feb"]), []).append((str(link["external"]), str(link.get("name") or link["external"])))
        groups = {name: [_item(link, people, linked) for link in sorted(group, key=lambda link: str(link["external"]))] for name, group in block.items()}
        if any(groups.values()):
            sources[source] = {"items": groups["items"], **({"decided": groups["decided"]} if groups["decided"] else {})}
    return {"format": FORMAT, "sources": sources}


def read_review_links(root: Any) -> Dict[str, Dict[str, Any]]:
    """``{source: links/<source>.json}`` of the archive at ``root`` for the sources that have the file; one that cannot be read raises."""
    out: Dict[str, Dict[str, Any]] = {}
    for source in SOURCES:
        path = Path(root) / "links" / f"{source}.json"
        if path.is_file():
            out[source] = json.loads(path.read_text(encoding="utf-8"))
    return out
