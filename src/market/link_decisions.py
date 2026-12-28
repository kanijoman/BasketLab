"""Staff decisions on the identity links (#1315): ``decisions/links.json`` of the external archive, next to ``decisions/bio.json``. They are taken on the review queue of Talent (#980, #1400) and brought here by
``talent-staff-data.yml``.

A decision is per (source, external id, FEB id) and is ``linked`` (the staff says it IS that person) or ``rejected`` (it is NOT: a wrong automatic link goes back to ``review`` with the others the rule saw, #1418, and
the person leaves its candidates). They are applied AFTER the automatic links, so the staff always wins and the result does not depend on the order of the decisions. One whose link or person no longer exists is an
``orphan``, reported and never silently dropped. With the source ``feb`` the pair is two ids of FEB, in no order: ``linked`` says they are one person and ``rejected`` that they are two (``identity_link_feb``, #1407). ``aliases`` are the other
ids of FEB the person had when it was decided: with the source ``feb`` a rejection is of all of them (#1413); ``link_run`` puts every decision on the person, whatever id it was taken on. The file is sorted and has no
timestamp (repeating a run changes no byte) and an invalid one stops the run. Pure functions except ``read_link_decisions``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Tuple, Union

FORMAT = 1
RELATIVE = Path("decisions") / "links.json"
SOURCES = ("fiba", "acb", "fbcyl", "ncaa", "feb")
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
    if source == "feb" and (not out["external"].startswith("feb:") or out["external"] == feb):
        raise ValueError(f"a decision on the ids of FEB needs two of them: {dict(entry)!r}")
    return {**out, **({"aliases": sorted(set(aliases))} if aliases else {})}


def _pair(d: Mapping[str, Any]) -> Tuple[str, ...]:
    """What a decision is on: two ids of FEB have no order."""
    return (d["source"], *(sorted((d["external"], d["feb"])) if d["source"] == "feb" else (d["external"], d["feb"])))


def parse_link_decisions(entries: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The validated decisions sorted by source, external id, FEB id; two on one pair or two ``linked`` for one player of another source are an error (a person of FEB may have three ids, #1407)."""
    checked = sorted((_check(e) for e in entries), key=lambda d: (d["source"], d["external"], d["feb"], d["status"]))
    statuses: Dict[Tuple[str, ...], str] = {}
    linked = set()
    for d in checked:
        pair, player = _pair(d), (d["source"], d["external"])
        if pair in statuses:
            raise ValueError(f"the same decision twice: {d['external']} {d['feb']} {d['status']}" if statuses[pair] == d["status"] else f"{d['external']} {d['feb']} is both linked and rejected")
        statuses[pair] = d["status"]
        if d["status"] == "linked" and d["source"] != "feb":
            if player in linked:
                raise ValueError(f"two staff links for {d['external']}")
            linked.add(player)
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
    """The link without the person that was rejected, and whether she was in it."""
    seen = link.get("candidates") or []
    others = [c for c in seen if c.get("feb") != feb]
    if link.get("status") == "linked" and link.get("feb") == feb:
        return {**link, "status": "review", "feb": None, "shared": [], "candidates": others}, True
    return ({**link, "candidates": others}, True) if len(others) != len(seen) else (link, False)


def apply_link_decisions(links: Iterable[Mapping[str, Any]], decisions: Iterable[Mapping[str, Any]], source: str, known_feb: Iterable[str]) -> Tuple[List[Dict[str, Any]], Outcome]:
    """``(links, outcome)``: the automatic ``links`` of ``source`` with the staff decisions applied on top (rejections first, then the staff links) and what happened to each decision.

    ``known_feb`` are the FEB persons that exist (a decision on another is an orphan)."""
    by_external = {str(l["external"]): dict(l) for l in links}
    order = [str(l["external"]) for l in links]
    known = set(known_feb)
    outcome: Outcome = {"applied": [], "orphans": []}
    mine = [d for d in parse_link_decisions(decisions) if d["source"] == source]
    for d in sorted(mine, key=lambda d: (d["status"] != "rejected", d["external"], d["feb"])):
        who = {"external": d["external"], "feb": d["feb"], "status": d["status"]}
        if d["external"] not in by_external or d["feb"] not in known:
            outcome["orphans"].append(who)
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
    for told in outcome.values():
        told.sort(key=lambda w: (w["external"], w["feb"], w["status"]))
    return [by_external[e] for e in order], outcome
