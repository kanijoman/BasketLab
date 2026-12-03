"""What every publication shares (#1165): write a file only when its bytes changed (a publication that changes nothing leaves no diff), read a manifest of the expected schema and remove the sealed
files that no manifest references. The web data, the Talent data and the archive each had their own copy."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

COMPETITIONS = "competitions/"
INFO_KEYS = ("collection", "league", "games", "gender", "category", "age_group", "competition_label", "group_label", "members")      # what the root says of a competition (``contract.CompetitionInfo``)


def write_if_changed(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def read_manifest(path: Path, schema: Any) -> Optional[Dict[str, Any]]:
    """The manifest at ``path`` when it is readable, a JSON object and of ``schema``; otherwise None (nothing to keep from it)."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) and manifest.get("schema") == schema else None


def remove_unreferenced(out_dir: Path, prefix: str, referenced: Iterable[str]) -> None:
    """Remove the ``*.json`` of the folder ``prefix`` (``"players/"``) of ``out_dir`` whose path (``prefix + name``) is not in ``referenced``."""
    keep = set(referenced)
    for stale in (out_dir / prefix).glob("*.json"):
        if f"{prefix}{stale.name}" not in keep:
            stale.unlink()


def _compact(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str) + "\n").encode("utf-8")


def split_manifest(logical: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, bytes]]:
    """``(root, {file: bytes})`` of the whole manifest (#1140): the root ``index.json`` (what the selector reads of each competition and the file of its manifest) and the manifest of each competition
    (its rows entry, its sections and its report index), plain and named after its hash like every file of the publication. The same logical manifest gives the same bytes."""
    from src.local_data.contract import SCHEMA, SECTION_NAMES
    from src.local_data.export import file_name

    reports = {e["collection"]: e for e in logical.get("reports", [])}
    sections = {s: {e["collection"]: e for e in logical.get(s, [])} for s in SECTION_NAMES}
    files: Dict[str, bytes] = {}
    rows: List[Dict[str, Any]] = []
    for entry in logical["rows"]:
        name = entry["collection"]
        data = _compact({"collection": name, "rows": entry, "sections": {s: sections[s][name] for s in SECTION_NAMES if name in sections[s]}, **({"reports": reports[name]} if name in reports else {})})
        sha = hashlib.sha256(data).hexdigest()
        file = COMPETITIONS + file_name(f"{name}|manifest|{sha[:12]}")
        files[file] = data
        rows.append({**{k: entry[k] for k in INFO_KEYS if k in entry}, "manifest": {"file": file, "bytes": len(data), "sha256": sha}})
    root = {"schema": SCHEMA, **{k: logical[k] for k in ("v", "open_key", "sources") if k in logical}, "rows": rows}
    return root, files


def read_logical(out_dir: Path) -> Optional[Dict[str, Any]]:
    """The whole manifest of the publication in ``out_dir`` (what ``publish_web_data`` returns): the manifest of schema 1 as it is, or the root of schema 2 put together with the manifests of its
    competitions. ``None`` when there is no publication, it is of another schema or a piece is missing or unreadable (nothing to keep from it)."""
    out_dir = Path(out_dir)
    return logical_from(lambda path: (out_dir / path).read_bytes())


def logical_from(read: Callable[[str], bytes]) -> Optional[Dict[str, Any]]:
    """``read_logical`` over any source of the bytes of a path (a directory, a branch read with ``git show``): scripts that read a publication they have not got on disk use it."""
    from src.local_data.contract import LEGACY_SCHEMA, SCHEMA, SECTION_NAMES

    try:
        root = json.loads(read("index.json").decode("utf-8"))
    except Exception:  # noqa: BLE001 - no file, not JSON, a branch without it (``git show`` fails): there is no publication to read
        return None
    if not isinstance(root, dict) or root.get("schema") not in (LEGACY_SCHEMA, SCHEMA):
        return None
    if root["schema"] == LEGACY_SCHEMA:
        return root
    logical: Dict[str, Any] = {k: root[k] for k in ("schema", "v", "open_key", "sources") if k in root}
    logical.update(rows=[], reports=[], **{s: [] for s in SECTION_NAMES})
    try:
        for info in root["rows"]:
            part = json.loads(read(info["manifest"]["file"]).decode("utf-8"))
            logical["rows"].append(part["rows"])
            if "reports" in part:
                logical["reports"].append(part["reports"])
            for section, entry in part["sections"].items():
                logical[section].append(entry)
    except Exception:  # noqa: BLE001 - a piece that is missing or unreadable: nothing to keep from this publication
        return None
    return logical
