"""The index person -> competitions of ``talent-data`` (#1141): which competitions hold rows of each person, in a few sealed shards.

The profile and the comparison of Talent opened EVERY competition of the league of a player (129 files, 15.7 MB) to find the two or three where he plays. The publication says it: the persons are split in
``SHARDS`` files by the CRC-32 of their id (the browser computes the same, ``market/data.ts``), each ``{format, shard, persons: {person_id: [competition keys]}}``, sealed for the same scope as the rows. A person
that changes competition changes ONE shard; a corrected box score changes none (the file says who played where, not what he did).
"""
from __future__ import annotations

import json
import zlib
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from src.local_data.team_reports import seal_file

SHARDS = 32          # ≈ 800 persons and 7 KB compressed per shard with the 24,800 persons of today: a profile reads one
FORMAT = 1


def shard_of(person_id: str) -> int:
    """The shard of a person: the CRC-32 of his id (UTF-8) modulo ``SHARDS``."""
    return zlib.crc32(person_id.encode("utf-8")) % SHARDS


def shards_of(rows_by_key: Mapping[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """The ``SHARDS`` documents: every person with the (sorted) keys of the competitions where he has rows. A shard nobody falls in is published empty (a fixed list: the manifest says where each one is)."""
    persons: List[Dict[str, List[str]]] = [{} for _ in range(SHARDS)]
    for key in sorted(rows_by_key):
        for row in rows_by_key[key]:
            keys = persons[shard_of(row["person_id"])].setdefault(row["person_id"], [])
            if key not in keys:
                keys.append(key)
    return [{"format": FORMAT, "shard": n, "persons": {p: persons[n][p] for p in sorted(persons[n])}} for n in range(SHARDS)]


def seal_persons(out_dir: Path, sealer: Any, scope: str, subdir: str, kept: Optional[Dict[str, Any]], rows_by_key: Mapping[str, List[Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    """The sealed shards and their manifest entry ``{shards, files}``, or ``None`` when no competition has rows. ``kept`` is the entry of the previous publication: a shard that says the same keeps its bytes."""
    if not any(rows_by_key.values()):
        return None
    previous = (kept or {}).get("files") if (kept or {}).get("shards") == SHARDS else None
    files = []
    for document in shards_of(rows_by_key):
        plain = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        files.append(seal_file(out_dir, f"persons|{document['shard']}", plain, [scope], sealer, previous[document["shard"]] if previous else None, subdir))
    return {"shards": SHARDS, "files": files}
