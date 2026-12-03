"""The index of the reports of a competition in ``web-data`` (#638, #717, #1134): its team reports, the crest and photos of its teams and the scouting of its rivals.

The index (plain: the wraps are not secret) is named after its hash and lists one sealed file per team and mode. The team reports and the scouting are the most expensive work of a publication
(#1134: 93 % of a run), so each reuses its sealed files when nothing it reads changed:

- the **team reports** read the games of their competition: the fingerprint of the sections (rows and derived figures) and their own version of the code;
- the **scouting** also reads the cups and the leagues of its season (the cup games of each team, the category of each rival) and the catalogue (the level and the gender of each competition), so
  its fingerprint has the fingerprints of those collections, the hash of the catalogue and its own version of the code. A collection of the season that is not in the publication says nothing
  of whether it changed (the fingerprint a partial refresh keeps of it is from an older run): that scouting is always done again.

Both also keep the scopes they are sealed for (closing the beta seals everything again) and are done again when a file of theirs is gone. The images are always looked at (#717: a HEAD per image).
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from src.local_data.build_cache import DATABASE, REPOSITORY
from src.local_data.export import file_name
from src.local_data.images_export import seal_images
from src.local_data.publication import write_if_changed
from src.local_data.team_reports import MODES, seal_reports

REPORTS, SCOUTING, IMAGES = "reports/", "scouting/", "images/"
# The code of each kind of report (#1134), hashed like the sections (``build_cache.section_versions``), with the parts of the database they run (#1138, ``test_build_cache_trace``).
REPORT_MODULES = {"reports": ["src.local_data.team_reports", *REPOSITORY], "scouting": ["src.local_data.scouting_export", *DATABASE]}       # the scouting cannot be traced (mongomock lacks ``$dateFromString``): all of the database
_CONFIG = Path(__file__).resolve().parents[2] / "config"
CATALOGUE_FILES = ("competitions.json", "package_publish.json")       # the level and the gender of every competition, and the club of the publisher


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _hash(*parts: Any) -> str:
    return hashlib.sha256(_json(parts).encode("utf-8")).hexdigest()


def catalogue_digest() -> str:
    """The hash of what the scouting reads of the catalogue; a missing file counts as empty."""
    return _hash(*[(_CONFIG / name).read_bytes().decode("utf-8", errors="replace") if (_CONFIG / name).is_file() else "" for name in CATALOGUE_FILES])


def previous_reports(out_dir: Path, manifest: Optional[Dict[str, Any]]) -> Dict[Any, Dict[str, Any]]:
    """The entries of the reports already published, by ``(collection, team_id, mode, scope)``, in the order of their index."""
    old: Dict[Any, Dict[str, Any]] = {}
    for entry in (manifest or {}).get("reports", []):
        try:
            index = json.loads((out_dir / entry["file"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for report in index.get("reports", []):
            old[(entry["collection"], report["team_id"], report["mode"], report.get("scope"))] = {**report, "collection": entry["collection"]}
    return old


def scouting_season(handler: Any, collection: str) -> List[str]:
    """The other collections the scouting of ``collection`` reads: the FEB cups and leagues of its season (``scouting_scopes``); none for FBCYL (no cups, no categories)."""
    from src.live_prep.scouting_scopes import _feb_collections, season_of
    from src.utils.collection_utils import is_fbcyl

    season = season_of(collection)
    if is_fbcyl(collection) or not season:
        return []
    return [n for n in _feb_collections(handler) if n != collection and season_of(n) == season]


class ReportIndex:
    """What the indexes of one publication share: where they are written, the previous entries and memory, the versions of the code and the fingerprint of every competition."""

    def __init__(self, out_dir: Path, sealer: Any, old: Dict[Any, Dict[str, Any]], memory: Mapping[str, Any], versions: Mapping[str, str],
                 fingerprints: Mapping[str, str], on_section: Optional[Callable[[str, str, float, bool], None]] = None,
                 members: Optional[Mapping[str, List[str]]] = None) -> None:
        self.out_dir, self.sealer, self.old, self.memory, self.versions = out_dir, sealer, old, memory, versions
        self.fingerprints, self.on_section, self.members = fingerprints, on_section, members or {}

    def _sealed_for(self, collection: str) -> List[str]:
        return self.sealer.scopes_for([f"competicion:{collection}"]) if hasattr(self.sealer, "scopes_for") else []

    def _kept(self, collection: str, kind: str, key: Optional[str], wanted: Callable[[Dict[str, Any]], bool]) -> Optional[List[Dict[str, Any]]]:
        """The previous entries of ``kind`` when its key is the remembered one and every file of theirs is still there; ``None`` otherwise (compute)."""
        said = (self.memory.get(collection) or {}).get(kind) or {}
        if key is None or said.get("key") != key:
            return None
        entries = [e for k, e in self.old.items() if k[0] == collection and wanted(e)]
        if len(entries) != said.get("files") or not all((self.out_dir / e["file"]).is_file() for e in entries):
            return None
        return entries

    def _timed(self, collection: str, kind: str, key: Optional[str], wanted: Callable[[Dict[str, Any]], bool], compute: Callable[[], List[Dict[str, Any]]],
               memory: Dict[str, Any]) -> List[Dict[str, Any]]:
        started = time.time()
        entries = self._kept(collection, kind, key, wanted)
        reused = entries is not None
        if entries is None:
            entries = compute()
        if key is not None:
            memory[kind] = {"key": key, "files": len(entries)}
        if self.on_section:
            self.on_section(collection, kind, time.time() - started, reused)
        return entries

    def _scouting_key(self, handler: Any, collection: str) -> Optional[str]:
        season = scouting_season(handler, collection)
        if any(n not in self.fingerprints for n in season):
            return None
        return _hash(self.fingerprints[collection], {n: self.fingerprints[n] for n in season}, catalogue_digest(), self.versions.get("scouting"), self._sealed_for(collection))

    def publish(self, handler: Any, collection: str, scout: bool = False, scouting_service: Optional[Callable[[Any], Any]] = None,
                images: Any = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Seal the reports of a competition (and its scouting and the crest and photos of its teams, when asked) and write their index; returns its manifest entry and what to remember."""
        memory: Dict[str, Any] = {}
        key = _hash(self.fingerprints[collection], self.versions.get("reports"), self._sealed_for(collection))
        entries = self._timed(collection, "reports", key, lambda e: e["mode"] in MODES,
                              lambda: seal_reports(handler, collection, self.out_dir, self.sealer, self.old, REPORTS, self.members.get(collection)), memory)
        if images is not None:
            started = time.time()
            entries = entries + seal_images(handler.connection.client["BASKETBALL"][collection], collection, self.out_dir, self.sealer, self.old, IMAGES, images,
                                            members=self.members.get(collection))
            if self.on_section:
                self.on_section(collection, "images", time.time() - started, False)
        if scout:
            from src.local_data.scouting_export import seal_scouting

            entries = entries + self._timed(collection, "scouting", self._scouting_key(handler, collection), lambda e: e["mode"] == "scouting",
                                            lambda: seal_scouting(handler, collection, self.out_dir, self.sealer, self.old, SCOUTING, scouting_service), memory)
        reports = [{k: v for k, v in e.items() if k != "collection"} for e in entries]
        data = (_json({"collection": collection, "reports": reports}) + "\n").encode("utf-8")
        sha = hashlib.sha256(data).hexdigest()
        file = REPORTS + file_name(f"{collection}|index|{sha[:12]}")
        write_if_changed(self.out_dir / file, data)
        return {"collection": collection, "teams": len({r["team_id"] for r in reports}), "file": file, "bytes": len(data), "sha256": sha}, memory
