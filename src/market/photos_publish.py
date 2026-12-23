"""The photo of a player of Talent from the most recent source (#1274; decisions of 01/12 and 04/12/2026).

The photo of a FEB person is the one of the most recent source among his FEB rosters (the photo of FEB, which Talent shows as it always did, ``playerPhoto.ts``) and the external players linked to him
(``external_bio``: FIBA by the id of the player, ACB from its game page; #1232); on a tie FEB goes first, as in the rest of the bio. Only when an external one wins it is published: downloaded,
reduced and kept in the store of images shared with Analytics (``media_store``, #1273, through ``images_export``), never linked to the CDN of another site from the browser; when it cannot be had,
the next external one, and none at all leaves the photo of FEB.

``talent-data`` says it in ``photos``: ``SHARDS`` sealed files by the CRC-32 of the person (``persons_publish.shard_of``), each ``{format, shard, photos: {person_id: {media, key, type, sha, source,
season, url, size}}, missing: {person_id: [urls]}}``. A photo of the last publication is kept with no request but on the weekly day of the person (``images_export.reread_today``), when its size is
asked; a URL that was not there is not asked again until that day either.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from src.live_prep.package_scopes import open_sealed, scope_key
from src.local_data.images_export import first_photo, reread_today
from src.local_data.team_reports import seal_file
from src.market.bio import source_rank
from src.market.persons_publish import SHARDS, shard_of

FORMAT = 1
_KEPT = ("url", "size")


def _latest(roster_rows: Iterable[Mapping[str, Any]]) -> Dict[str, str]:
    latest: Dict[str, str] = {}
    for row in roster_rows:
        person, season = str(row["person_id"]), str(row.get("season") or "")
        latest[person] = max(latest.get(person, ""), season)
    return latest


def _ordered(feb_season: str, candidates: Sequence[Mapping[str, Any]]) -> List[Tuple[str, str, str]]:
    """``(url, source, season)`` of the external photos that come before the one of FEB: the most recent first, FEB first on a tie."""
    found = [(feb_season, "feb", "")] + [(str(c.get("season") or ""), str(c["source"]), str(c["photo"])) for c in candidates if c.get("photo")]
    out = []
    for season, source, url in sorted(found, key=lambda f: (f[0], -source_rank(f[1])), reverse=True):
        if source == "feb":
            break
        out.append((url, source, season))
    return out


def photo_urls(person: str, roster_rows: Iterable[Mapping[str, Any]], candidates: Sequence[Mapping[str, Any]]) -> List[str]:
    """The URLs of the external photos of ``person`` more recent than his FEB rosters, the preferred first; none when the photo of FEB wins."""
    return [url for url, _, _ in _ordered(_latest(roster_rows).get(person, ""), candidates)]


def _previous(out_dir: Path, sealer: Any, entry: Optional[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """What the last publication said of every person (``{photos, missing}`` merged by person), opened with the key of the scopes it was sealed for; nothing when it cannot be opened."""
    master = getattr(sealer, "master", None)
    out: Dict[str, Dict[str, Any]] = {}
    if not entry or not master or entry.get("shards") != SHARDS:
        return out
    for file in entry["files"]:
        try:
            doc = json.loads(open_sealed(json.loads((out_dir / file["file"]).read_text(encoding="utf-8")), file["wraps"], {w["scope"]: scope_key(master, w["scope"]) for w in file["wraps"]}))
        except Exception:  # noqa: BLE001 - a shard that cannot be read is a shard built again
            continue
        for person, photo in (doc.get("photos") or {}).items():
            out.setdefault(person, {}).update({"url": photo["url"], "size": photo["size"], "data": {k: photo[k] for k in ("media", "key", "type", "sha")}})
        for person, urls in (doc.get("missing") or {}).items():
            out.setdefault(person, {})["missing"] = urls
    return out


def seal_photos(out_dir: Any, sealer: Any, scope: str, subdir: str, kept: Optional[Mapping[str, Any]], persons: Iterable[str], roster_rows: Iterable[Mapping[str, Any]],
                external: Mapping[str, Sequence[Mapping[str, Any]]], source: Any, today: Optional[date] = None, on_result: Optional[Any] = None) -> Optional[Dict[str, Any]]:
    """The sealed shards of the photos of ``persons`` and their manifest entry ``{shards, files}``, or ``None`` when no external photo wins. ``source`` is the ``images_source.Source`` of the
    network with the store of images (``source.media``); ``kept`` the entry of the last publication. ``on_result(expected, photos, missing)`` gets who should have an external photo, the photos
    published and the candidate URLs that could not be had (the coverage report, #1314), also when nothing is published."""
    out_dir, today = Path(out_dir), today or date.today()
    latest, previous = _latest(roster_rows), _previous(out_dir, sealer, kept)
    photos: Dict[str, Dict[str, Any]] = {}
    missing: Dict[str, List[str]] = {}
    expected: List[str] = []
    for person in sorted(set(persons)):
        ordered = _ordered(latest.get(person, ""), external.get(person, []))
        if not ordered:
            if any(str(c.get("season") or "") > latest.get(person, "") for c in external.get(person, [])):
                expected.append(person)              # a more recent external source with no photo to give: a hole of the coverage (it publishes nothing: FEB's photo stays)
            continue
        expected.append(person)
        (ref, size), url, absent = first_photo([u for u, _, _ in ordered], previous.get(person, {}), source, reread_today(person, today))
        if absent:
            missing[person] = absent
        if ref:
            _, where, season = next(o for o in ordered if o[0] == url)
            photos[person] = {**ref, "source": where, "season": season, "url": url, "size": size}
    if on_result:
        on_result(expected, photos, missing)
    if not photos:
        return None
    files = []
    old = (kept or {}).get("files") if (kept or {}).get("shards") == SHARDS else None
    for n in range(SHARDS):
        doc = {"format": FORMAT, "shard": n, "photos": {p: v for p, v in photos.items() if shard_of(p) == n}, "missing": {p: v for p, v in missing.items() if shard_of(p) == n}}
        plain = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        files.append(seal_file(out_dir, f"photos|{n}", plain, [scope], sealer, old[n] if old else None, subdir))
    return {"shards": SHARDS, "files": files}
