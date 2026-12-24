"""Staff decisions on the identity links (#1315): ``decisions/links.json`` of the external archive, next to ``decisions/bio.json``. They are taken on the review queue of Talent (#980, #1400) and brought here by
``talent-staff-data.yml``.

A decision is per (source, external id, FEB id) and is ``linked`` (the staff says it IS that person) or ``rejected`` (it is NOT: a wrong automatic link goes back to ``review`` and the person leaves its
candidates). They are applied AFTER the automatic links, so the staff always wins and the result does not depend on the order of the decisions. A decision whose FEB person has an alias it did not
acknowledge (its ``aliases`` list: the other ids of the same person it knew of) is ``invalidated`` and not applied (the person may be another id now), and one whose link or person no longer exists is an
``orphan``; both are reported, never silently dropped. The file is sorted and has no timestamp (repeating a run changes no byte) and an invalid one stops the run. Pure functions except ``read_link_decisions``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

FORMAT = 1
RELATIVE = Path("decisions") / "links.json"
SOURCES = ("fiba", "acb", "fbcyl", "ncaa")
STATUSES = ("linked", "rejected")
STAFF_METHOD = "staff"

Outcome = Dict[str, List[Dict[str, Any]]]


def _text(entry: Mapping[str, Any], key: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"a link decision needs a {key}: {dict(entry)!r}")
    return value.strip()


def _check(entry: Any) -> Dict[str, Any]:
    if not isinstance(entry, Mapping):
        raise ValueError(f"a link decision is an object: {entry!r}")
    source, status, feb = _text(entry, "source"), _text(entry, "status"), _text(entry, "feb")
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r} (one of {', '.join(SOURCES)})")
    if status not in STATUSES:
        raise ValueError(f"status must be linked or rejected: {status!r}")
    if not feb.startswith("feb:") or len(feb) == 4:
        raise ValueError(f"feb must be a FEB person id (feb:<id>): {feb!r}")
    aliases = entry.get("aliases") or []
    if not isinstance(aliases, list) or not all(isinstance(a, str) and a.startswith("feb:") for a in aliases):
        raise ValueError(f"aliases must be a list of FEB person ids: {aliases!r}")
    out = {"source": source, "external": _text(entry, "external"), "feb": feb, "status": status, "reason": _text(entry, "reason"), "by": _text(entry, "by")}
    return {**out, **({"aliases": sorted(set(aliases))} if aliases else {})}


def parse_link_decisions(entries: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The validated decisions sorted by source, external id, FEB id; two ``linked`` for one external or one decision twice are an error."""
    checked = sorted((_check(e) for e in entries), key=lambda d: (d["source"], d["external"], d["feb"], d["status"]))
    seen_links, seen = set(), set()
    statuses: Dict[Tuple[str, str, str], str] = {}
    for d in checked:
        if statuses.setdefault((d["source"], d["external"], d["feb"]), d["status"]) != d["status"]:
            raise ValueError(f"{d['external']} {d['feb']} is both linked and rejected")
        if d["status"] == "linked":
            if (d["source"], d["external"]) in seen_links:
                raise ValueError(f"two staff links for {d['external']}")
            seen_links.add((d["source"], d["external"]))
        if (d["source"], d["external"], d["feb"], d["status"]) in seen:
            raise ValueError(f"the same decision twice: {d['external']} {d['feb']} {d['status']}")
        seen.add((d["source"], d["external"], d["feb"], d["status"]))
    return checked


def read_link_decisions(root: Union[str, Path, None]) -> List[Dict[str, Any]]:
    """The decisions of ``root/decisions/links.json``; no folder or no file means none."""
    if not root or not (Path(root) / RELATIVE).exists():
        return []
    document = json.loads((Path(root) / RELATIVE).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise ValueError(f"{RELATIVE}: an object with format {FORMAT} is expected")
    entries = document.get("decisions", [])
    if not isinstance(entries, list):
        raise ValueError(f"{RELATIVE}: decisions must be a list")
    return parse_link_decisions(entries)


def dump_link_decisions(entries: Iterable[Mapping[str, Any]]) -> str:
    """The text of ``links.json``: validated, sorted, no timestamp."""
    return json.dumps({"format": FORMAT, "decisions": parse_link_decisions(entries)}, ensure_ascii=False, indent=1) + "\n"


def _reject(link: Dict[str, Any], feb: str) -> Tuple[Dict[str, Any], bool]:
    if link.get("status") == "linked" and link.get("feb") == feb:
        return {**link, "status": "review", "feb": None, "shared": [], "candidates": []}, True
    candidates = [c for c in link.get("candidates") or [] if c.get("feb") != feb]
    if len(candidates) != len(link.get("candidates") or []):
        return {**link, "candidates": candidates}, True
    return link, False


def apply_link_decisions(links: Iterable[Mapping[str, Any]], decisions: Iterable[Mapping[str, Any]], source: str, known_feb: Iterable[str],
                         aliases: Optional[Mapping[str, Iterable[str]]] = None) -> Tuple[List[Dict[str, Any]], Outcome]:
    """``(links, outcome)``: the automatic ``links`` of ``source`` with the staff decisions applied on top (rejections first, then the staff links) and what happened to each decision.

    ``known_feb`` are the FEB persons that exist (a decision on another is an orphan) and ``aliases`` is ``{FEB id: the other ids of the same person}`` (``link_audit.alias_groups``)."""
    by_external = {str(l["external"]): dict(l) for l in links}
    order = [str(l["external"]) for l in links]
    known, aliases = set(known_feb), {k: sorted(v) for k, v in (aliases or {}).items()}
    outcome: Outcome = {"applied": [], "orphans": [], "invalidated": []}
    mine = [d for d in parse_link_decisions(decisions) if d["source"] == source]
    for d in sorted(mine, key=lambda d: (d["status"] != "rejected", d["external"], d["feb"])):
        who = {"external": d["external"], "feb": d["feb"], "status": d["status"]}
        if d["external"] not in by_external or d["feb"] not in known:
            outcome["orphans"].append(who)
            continue
        unknown = sorted(set(aliases.get(d["feb"], [])) - set(d.get("aliases", [])))
        if unknown:
            outcome["invalidated"].append({**who, "aliases": unknown})
            continue
        if d["status"] == "linked":
            link = {k: v for k, v in by_external[d["external"]].items() if k != "candidates"}
            by_external[d["external"]] = {**link, "status": "linked", "feb": d["feb"], "method": STAFF_METHOD, "shared": []}
            outcome["applied"].append(who)
        else:
            changed, did = _reject(by_external[d["external"]], d["feb"])
            by_external[d["external"]] = changed
            if did:
                outcome["applied"].append(who)
    outcome["applied"].sort(key=lambda w: (w["external"], w["feb"], w["status"]))
    for key in ("orphans", "invalidated"):
        outcome[key].sort(key=lambda w: (w["external"], w["feb"], w["status"]))
    return [by_external[e] for e in order], outcome
