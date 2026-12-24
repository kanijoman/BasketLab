"""Audit of the identity links (#1315, phase 1 of the business plan): what changed between two runs.

A new homonym in the rosters can degrade a ``linked`` link to ``review`` and split a career in silence. ``link_changes`` compares two ``links/<source>.json`` documents and ``audit_report`` puts the changes, with what
happened to the staff decisions (``link_decisions``), in one text with a fixed order and no timestamp. Pure functions over the data the run already reads."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Optional

FORMAT = 2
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


def audit_report(source: str, changes: List[Dict[str, Any]], decisions: Mapping[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """The audit of one run: ``alerts`` (how many changes are in ``ALERTS``), the changes and what happened to each staff decision (applied, orphans)."""
    return {"format": FORMAT, "source": source, "alerts": sum(1 for c in changes if c["change"] in ALERTS), "changes": changes, "decisions": dict(decisions)}


def dump_audit(report: Mapping[str, Any]) -> str:
    """The text of the audit: fixed order, no timestamp."""
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"
