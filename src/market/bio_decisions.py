"""Staff overrides of the Talent bio (#1027, phase 1): ``decisions/bio.json`` of the external archive (``basketlab-archive-ext``), next to ``decisions/links.json``.

FEB leaves the position to the club and it is often wrong (a centre listed as a 176 cm «Escolta»), so the staff can say the value of a field of a person, with the reason and the source. The pipeline
applies it with PRIORITY OVER EVERY SOURCE (``season_rows.attach_bio``) and labels it ``staff`` in ``bio_from``. The file is sorted and has no timestamp, so repeating a run changes no byte; an invalid
or duplicated decision fails loudly (a silently skipped correction would publish the wrong data again). Pure functions except ``read_bio_decisions``.
"""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Union

from src.market.bio import HEIGHT_RANGE_CM, canonical_position, position_group
from src.market.countries import country

FORMAT = 1
RELATIVE = Path("decisions") / "bio.json"
STAFF = "staff"                                    # what ``bio_from`` says for a decided field
FIELDS = ("full_name", "birth", "height", "nationality", "position")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")

Decisions = Dict[str, Dict[str, Dict[str, Any]]]


def _value(field: str, value: Any) -> Any:
    """The value in the form the rows publish, or ``ValueError``."""
    if field == "height":
        if isinstance(value, bool) or not isinstance(value, int) or not HEIGHT_RANGE_CM[0] <= value <= HEIGHT_RANGE_CM[1]:
            raise ValueError(f"height must be whole cm between {HEIGHT_RANGE_CM[0]} and {HEIGHT_RANGE_CM[1]}: {value!r}")
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} needs a text value: {value!r}")
    if field == "position":
        canonical = canonical_position(value)
        if canonical is None:
            raise ValueError(f"not a position (Base, Escolta, Alero, Ala-Pívot, Pívot): {value!r}")
        return canonical
    if field == "birth":
        try:
            if not _ISO.match(value):
                raise ValueError
            datetime.date.fromisoformat(value)
        except ValueError:
            raise ValueError(f"birth must be a real date as YYYY-MM-DD: {value!r}") from None
    return " ".join(value.split())


def _check(entry: Any) -> Dict[str, Any]:
    if not isinstance(entry, Mapping):
        raise ValueError(f"a decision is an object: {entry!r}")
    person, field = entry.get("person_id"), entry.get("field")
    if not isinstance(person, str) or not person:
        raise ValueError(f"a decision needs a person_id: {entry!r}")
    if field not in FIELDS:
        raise ValueError(f"unknown field {field!r} (one of {', '.join(FIELDS)})")
    for key in ("reason", "source"):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise ValueError(f"the decision of {person} {field} needs a {key}")
    return {"person_id": person, "field": field, "value": _value(field, entry.get("value")), "reason": entry["reason"].strip(), "source": entry["source"].strip()}


def parse_decisions(entries: Iterable[Mapping[str, Any]]) -> Decisions:
    """``{person id: {field: decision}}`` of the validated entries; two decisions for one person and field are an error."""
    out: Decisions = {}
    for entry in entries:
        checked = _check(entry)
        fields = out.setdefault(checked["person_id"], {})
        if checked["field"] in fields:
            raise ValueError(f"two decisions for {checked['person_id']} {checked['field']}")
        fields[checked["field"]] = checked
    return out


def read_bio_decisions(root: Union[str, Path, None]) -> Decisions:
    """The decisions of ``root/decisions/bio.json`` (the external archive); no folder or no file means none."""
    if not root:
        return {}
    path = Path(root) / RELATIVE
    if not path.exists():
        return {}
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise ValueError(f"{path}: an object with format {FORMAT} is expected")
    entries = document.get("decisions", [])
    if not isinstance(entries, list):
        raise ValueError(f"{path}: decisions must be a list")
    return parse_decisions(entries)


def dump_decisions(entries: Iterable[Mapping[str, Any]]) -> str:
    """The text of ``bio.json``: validated, sorted by person and field, no timestamp, so the same decisions are the same bytes."""
    checked: List[Dict[str, Any]] = sorted((_check(e) for e in entries), key=lambda e: (e["person_id"], e["field"]))
    parse_decisions(checked)
    return json.dumps({"format": FORMAT, "decisions": checked}, ensure_ascii=False, indent=1) + "\n"


def apply_decisions(bio: Dict[str, Any], decided: Optional[Mapping[str, Mapping[str, Any]]]) -> Dict[str, Any]:
    """``bio`` (what ``_bio_of`` made) with the decided fields replaced and labelled ``staff`` in ``bio_from``; the position also sets the coarse ``position_group`` and a decided nationality leads ``nationalities``."""
    if not decided:
        return bio
    out = {**bio, "bio_from": dict(bio["bio_from"]), "bio_trust": dict(bio.get("bio_trust", {}))}
    for field, decision in decided.items():
        out[field] = decision["value"]
        out["bio_from"][field] = STAFF
        out["bio_trust"][field] = STAFF
    if "position" in decided:
        out["position_group"] = position_group(decided["position"]["value"])
    if "nationality" in decided:
        name = country(decided["nationality"]["value"])
        out["nationality"] = name
        out["nationalities"] = [name] + [n for n in bio.get("nationalities", []) if n != name]
    if "birth" in decided:
        out["bio_conflict"] = [c for c in bio.get("bio_conflict", []) if c != "birth"]
    return out
