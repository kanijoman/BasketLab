"""What every publication shares (#1165): write a file only when its bytes changed (a publication that changes nothing leaves no diff), read a manifest of the expected schema and remove the sealed
files that no manifest references. The web data, the Talent data and the archive each had their own copy."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, Optional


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
