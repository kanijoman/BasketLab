"""The cleaning of the store of images (#1275): what no publication uses any more leaves ``web-media`` after a grace period.

The store (``media_store``, #1273) only grows: each publication adds what is new and never deletes, so that the three that write to it (``web-data``, ``web-data-ext``, ``talent-data``) never touch the
same file. The indexes (``index/<writer>.json``) say what the LAST run of each one used; a file of ``m/`` that no index names is a candidate. It is deleted only after ``GRACE_DAYS`` without being named: a
publication pushes its images before its data, and a page that is already open may still read data that names an image the new index has dropped. The day each candidate was first seen is kept in
``index/gc.json``, in the branch itself (no clock, no other storage: the count travels with what it counts).

Guards: with no index at all nothing is deleted (every file would be a candidate) and an index that cannot be read stops the cleaning, because what it names would be deleted. The deleted files stay in
the history of git: the workflow replaces the branch with ONE commit to give the space back (``.github/workflows/web-media-gc.yml``).
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Set

GRACE_DAYS = 7
STATE = "gc.json"                 # in ``index/``: not an index of a writer, it names no image


class MediaGcError(Exception):
    """The cleaning cannot be done safely: nothing was deleted."""


def referenced(root: Path) -> Set[str]:
    """The files (``m/<name>``) that any index names. ``MediaGcError`` with no index or with one that cannot be read."""
    folder = Path(root) / "index"
    paths = sorted(p for p in folder.glob("*.json") if p.name != STATE) if folder.is_dir() else []
    if not paths:
        raise MediaGcError("there is no index of any publication in the store: nothing is deleted")
    named: Set[str] = set()
    for path in paths:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            named.update(entry["media"] for entry in (document.get("images") or {}).values())
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise MediaGcError(f"the index of {path.stem} cannot be read ({type(error).__name__}): nothing is deleted") from error
    return named


def _read_state(root: Path) -> Dict[str, str]:
    path = root / "index" / STATE
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8")).get("first_unreferenced") or {}
        valid: Dict[str, str] = {}
        for name, day in dict(raw).items():
            try:
                valid[name] = date.fromisoformat(day).isoformat()
            except (ValueError, TypeError):
                continue                                            # an entry that is not a day starts its wait again (review of #1288)
        return valid
    except (ValueError, TypeError, AttributeError):
        return {}                                                   # a count that cannot be read starts again: it only makes the wait longer


def collect(root: Any, today: date, grace_days: int = GRACE_DAYS) -> Dict[str, Any]:
    """Delete the files of ``m/`` that have been unreferenced for ``grace_days`` and note the new candidates; returns ``{kept, candidates, deleted, freed_bytes}``."""
    root = Path(root)
    named = referenced(root)
    store = root / "m"
    present = {p.name: p for p in store.iterdir() if p.is_file()} if store.is_dir() else {}
    previous = _read_state(root)
    seen: Dict[str, str] = {}
    deleted = freed = 0
    for name, path in sorted(present.items()):
        if f"m/{name}" in named:
            continue                                                # named again (or still): its wait, if any, is over
        first = date.fromisoformat(previous.get(name, today.isoformat()))
        if today - first >= timedelta(days=grace_days):
            freed += path.stat().st_size
            path.unlink()
            deleted += 1
        else:
            seen[name] = first.isoformat()
    state = root / "index" / STATE
    document = json.dumps({"format": 1, "grace_days": grace_days, "first_unreferenced": dict(sorted(seen.items()))}, indent=0, sort_keys=True) + "\n"
    if not state.is_file() or state.read_text(encoding="utf-8") != document:
        state.write_text(document, encoding="utf-8")
    return {"kept": len(present) - deleted - len(seen), "candidates": len(seen), "deleted": deleted, "freed_bytes": freed}
