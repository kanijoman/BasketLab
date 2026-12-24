"""The staff decisions and the audit of one ``run_identity_links.py`` run (#1315): the automatic links of a source go in, what ``links/<source>.json`` says (the links with the decisions of ``decisions/links.json``
applied, and those decisions as this run saw them, for the review queue) and the audit come out.

The aliases are looked for in the FEB rosters of the external archive; with the games of FEB (``games``) the groups where two ids shared a box are dropped (two people). The previous run is the
``links/<source>.json`` that is about to be replaced (none the first time, or in CI, where the file is not written back: then there are no changes, only aliases and decisions)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from src.market.link_audit import alias_groups, alias_map, audit_report, co_appearing, link_changes
from src.market.link_decisions import apply_link_decisions, read_link_decisions
from src.market.roster_store import read_rosters


def _known_feb(links: Iterable[Dict[str, Any]], rosters: Iterable[Dict[str, Any]]) -> set:
    known = {str(r["person_id"]) for r in rosters if r.get("person_id")}
    for link in links:
        known.update(x for x in [link.get("feb"), *[c.get("feb") for c in link.get("candidates") or []]] if x)
    return known


def _with_aliases(links: List[Dict[str, Any]], aliases: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    """The review candidates that have FEB aliases carry them (``aliases``: the other ids of the same person), so the staff acknowledges them in the decision it proposes (#1370); the others are untouched."""
    out = []
    for link in links:
        candidates = [{**c, "aliases": aliases[c["feb"]]} if aliases.get(c.get("feb")) else c for c in link.get("candidates") or []]
        out.append({**link, "candidates": candidates} if link.get("candidates") else link)
    return out


def _seen(decisions: Iterable[Dict[str, Any]], aliases: Dict[str, List[str]], orphans: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The decisions of the staff as this run saw them (#1400): each with the aliases its person has TODAY (the decision itself keeps the ones it acknowledged: with a new one it is not applied) and ``orphan`` when the
    player or the person is no longer there to apply it to. Without the reason and the author, which nobody reads here."""
    gone = {(who["external"], who["feb"]) for who in orphans}
    return [{"external": d["external"], "feb": d["feb"], "status": d["status"], **({"aliases": aliases[d["feb"]]} if aliases.get(d["feb"]) else {}),
             **({"orphan": True} if (d["external"], d["feb"]) in gone else {})} for d in decisions]


def settle(root: Path, source: str, links: List[Dict[str, Any]], games: Iterable[Dict[str, Any]] = ()) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """``(document, audit report)``: ``document`` is what ``links/<source>.json`` says, the ``links`` with the staff decisions on top and the ``decisions`` on its players, when there are any (``_seen``). An invalid
    ``decisions/links.json`` raises ``ValueError`` before anything is written."""
    decisions = [d for d in read_link_decisions(root) if d["source"] == source]
    rosters = read_rosters(root / "rosters")
    groups = alias_groups(rosters)
    if groups:
        together = co_appearing(games, {m for g in groups for m in g})
        groups = alias_groups(rosters, together)
    aliases = alias_map(groups)
    settled, outcome = apply_link_decisions(links, decisions, source, _known_feb(links, rosters), aliases)
    settled = _with_aliases(settled, aliases)
    target = root / "links" / f"{source}.json"
    previous = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else None
    document = {"links": settled, **({"decisions": _seen(decisions, aliases, outcome["orphans"])} if decisions else {})}
    return document, audit_report(source, link_changes(previous, document), groups, outcome)
