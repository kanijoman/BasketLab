"""The sources of data, one registry with their capabilities (#1162): ``config/sources.json``, read here and by the web (``frontend/src/lib/sources.ts``).

Each source names how its people are identified (``person_prefix``: ``feb:10100``) and what it can do (``can``: ``talent`` its rows are published in Talent, ``live_rosters`` the live
package may ask FEB's service for the roster of its teams). A source or a capability that is not in the file is a ``KeyError``, never a default.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from .collection_utils import is_fbcyl

_REGISTRY = json.loads((Path(__file__).resolve().parents[2] / "config" / "sources.json").read_text(encoding="utf-8"))
SOURCES: Dict[str, Dict[str, Any]] = _REGISTRY["sources"]
CAPABILITIES = tuple(_REGISTRY["capabilities"])
_BY_PREFIX = {s["person_prefix"]: name for name, s in SOURCES.items()}


def person_id(source: str, key: Any) -> str:
    """The id of a person of ``source``: ``feb:10100``, ``fbcyl:<uuid>``."""
    return f"{SOURCES[source]['person_prefix']}:{key}"


def source_of_person(pid: Any) -> Optional[str]:
    """The source a person id belongs to, or None when its prefix is not a known one."""
    prefix, sep, _ = str(pid or "").partition(":")
    return _BY_PREFIX.get(prefix) if sep else None


def source_of_collection(collection_name: str) -> str:
    """The source of a MongoDB collection of games: FBCYL's start with ``FBCYL_``, any other is FEB's."""
    return "fbcyl" if is_fbcyl(collection_name) else "feb"


def can(source: str, capability: str) -> bool:
    return bool(SOURCES[source]["can"][capability])
