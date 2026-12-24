"""One id per person of FEB (#1407). ``links/feb.json`` (``identity_link_feb``) says which ids are somebody under another one; here the id that stays is put in what the games, the rosters and the staff say of the
others. ``links`` is ``{id: FEB person id}`` and may bring the links of the other sources too: their ids are never replaced, a linked row of FBCYL keeps its own and says ``linked_to``. Pure functions.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

FEB = "feb:"


def feb_ids(links: Mapping[str, str]) -> Dict[str, str]:
    """The ids of FEB that are somebody under another id."""
    return {pid: person for pid, person in links.items() if pid.startswith(FEB)}


def one_id(pid: str, links: Mapping[str, str]) -> str:
    return links.get(pid, pid) if pid.startswith(FEB) else pid


def rows_with_one_id(rows: Iterable[Mapping[str, Any]], links: Mapping[str, str]) -> List[Dict[str, Any]]:
    """The rows of the rosters (``person_id``)."""
    return [{**row, "person_id": one_id(str(row["person_id"]), links)} if row.get("person_id") else dict(row) for row in rows]


def decisions_with_one_id(decisions: Mapping[str, Mapping[str, Any]], links: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """The decisions of the staff on the bio (``{person: {field: decision}}``): on one field, the one taken on the id that stays counts."""
    out: Dict[str, Dict[str, Any]] = {}
    for pid in sorted(decisions, key=lambda pid: (one_id(pid, links) == pid, pid)):
        out.setdefault(one_id(pid, links), {}).update(decisions[pid])
    return out
