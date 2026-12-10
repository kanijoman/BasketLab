"""Coverage of the bio of the Talent rows (#1314, phase 1 of the business plan: a club trusts the data it judges a candidate with).

``coverage_report`` says, per competition and season, how many rows (and how much of the court time) say position, height, birth and nationality, and lists the PERSONS with most minutes that
still miss a field: the ones to fix with ``decisions/bio.json`` (``bio_decisions``, #1027) or with another linked source. A value counts only when it says something (``None``, ``""`` and ``0``
are holes, as in the profile). A person is judged like the profile does (``bioOf``): a field is missing only when NO row of the person says it, and a FBCYL row linked to a FEB person counts under
that person. Pure functions over the rows ``publish`` already builds (``run_talent_data.py --coverage`` runs WITH the publication, so it needs what the publication needs; the report itself reads nothing else); the text has
no timestamp and a fixed order, so repeating it changes no byte. Photos are NOT covered yet: they are not in the rows (``photos_publish`` seals only the external ones apart, and FEB serves its photo by id with no way
to know it exists without a request), so a person with every field and no photo is not a gap here (pending in #1314).
"""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Mapping

FORMAT = 1
FIELDS = ("position", "height", "birth", "nationality")
DEFAULT_LIMIT = 100


def _says(row: Mapping[str, Any], field: str) -> bool:
    return bool(row.get(field))


def _minutes(row: Mapping[str, Any]) -> float:
    value = row.get("minutes")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0.0


def _pct(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def _competition(key: str, rows: List[Mapping[str, Any]]) -> Dict[str, Any]:
    total = sum(_minutes(r) for r in rows)
    fields = {}
    for field in FIELDS:
        said = [r for r in rows if _says(r, field)]
        fields[field] = {"rows": len(said), "pct": _pct(len(said), len(rows)), "minutes_pct": _pct(sum(_minutes(r) for r in said), total)}
    return {"key": key, "rows": len(rows), "fields": fields}


def _gaps(rows_by_key: Mapping[str, List[Mapping[str, Any]]], limit: int) -> List[Dict[str, Any]]:
    persons: Dict[str, Dict[str, Any]] = {}
    for key in sorted(rows_by_key):
        for row in rows_by_key[key]:
            who = str(row.get("linked_to") or row["person_id"])
            entry = persons.setdefault(who, {"minutes": 0.0, "said": set(), "competitions": [], "name": (0.0, "", "")})
            entry["minutes"] += _minutes(row)
            entry["said"].update(f for f in FIELDS if _says(row, f))
            if key not in entry["competitions"]:
                entry["competitions"].append(key)
            label = str(row.get("full_name") or row.get("name") or "")
            if (_minutes(row), label) > entry["name"][:2]:
                entry["name"] = (_minutes(row), label, key)
    out = []
    for who, e in persons.items():
        missing = [f for f in FIELDS if f not in e["said"]]
        if missing:
            out.append({"person_id": who, "name": e["name"][1], "minutes": int(round(e["minutes"])), "missing": missing, "competitions": e["competitions"]})
    out.sort(key=lambda g: (-g["minutes"], g["person_id"]))
    return out[:limit]


def coverage_report(rows_by_key: Mapping[str, Iterable[Mapping[str, Any]]], limit: int = DEFAULT_LIMIT) -> Dict[str, Any]:
    """``{"format", "competitions": [{key, rows, fields: {field: {rows, pct, minutes_pct}}}], "gaps": [{person_id, name, minutes, missing, competitions}]}``; competitions by key, gaps by minutes (seconds) then id."""
    materialised: Dict[str, List[Mapping[str, Any]]] = {key: list(rows) for key, rows in rows_by_key.items()}
    return {"format": FORMAT, "competitions": [_competition(key, materialised[key]) for key in sorted(materialised)], "gaps": _gaps(materialised, limit)}


def dump_report(report: Mapping[str, Any]) -> str:
    """The text of the report: fixed key order, no timestamp."""
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"
