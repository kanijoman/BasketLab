"""The publication of the external sources, ``web-data-ext`` (#884): the same pipeline as ``web-data`` over ACB, FIBA and NCAA, in a publication of its own.

It restores the archive of each source into the database of the run, leaves out the games that do not reconcile with their official box (they stay in the archive flagged ``_reliable: false`` but never enter rates,
percentiles or the published rows; the database of the run is ephemeral, the archive is not touched) and publishes only the external competitions of the catalogue with ``publish_web_data``. The manifest carries
the ``league`` of each competition (its source) and the freshness of each source (``sources``): a failed run still publishes the rows of the last good one and says so.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from src.external.fiba_calendar import event_calendar
from src.external.ncaa_calendar import archived_scores, conference_calendar
from src.external.refresh import SCHEDULE, STATUS
from src.external.team_images import external_source
from src.external.source_ratings import source_ratings
from src.local_data.archive import MANIFEST, load_archive
from src.local_data.web_data import publish_web_data
from src.services.competition_catalogue import external_collections
from src.utils.collection_utils import EXTERNAL_SOURCES


def _status(folder: Path) -> Dict[str, Any]:
    path = folder / STATUS
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _facts(entry: Dict[str, Any]) -> Dict[str, Any]:
    """What the selector reads of an external competition: its category and age group (a youth championship of FIBA is ``formacion`` with its ``U16`` or ``U18``, as in the catalogue), the name people read and,
    for NCAA, its conference as the group."""
    from src.services.competition_category import category_facts

    facts = category_facts(entry)
    facts.setdefault("label", f"{entry['league'].upper()} {entry['competition']}")
    return {**facts, **({"group_label": entry["conference"]} if entry.get("conference") else {})}


def conference_members(collection: Any, conference_id: str) -> List[str]:
    """The ids of the teams of the conference ``conference_id`` that appear in the games of its competition (#1103). A conference competition of NCAA keeps every game whose HOME team belongs to it, so the
    visitors of other conferences (and the teams that are not Division I, which have no conference) are in the rows with a game or two: the web lists only the members. Sorted, for a stable manifest."""
    members = set()
    for doc in collection.find({}, {"HEADER.TEAM.id": 1, "HEADER.TEAM.conference_id": 1}):
        for team in (doc.get("HEADER") or {}).get("TEAM") or []:
            if team.get("conference_id") is not None and str(team["conference_id"]) == str(conference_id):
                members.add(str(team["id"]))
    return sorted(members)


SEASON_RATINGS = ("ncaa",)       # the sources whose competitions read the ratings of the whole season of the source (#1101, decision of 01/12/2026): one competition per conference


def season_ratings(db: Any, names: List[str], wanted: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """``{competition: ratings payload}``: every competition of a source of ``SEASON_RATINGS`` gets the ratings of all the published competitions of its source, sex and season."""
    groups: Dict[Any, List[str]] = {}
    for name in names:
        entry = wanted[name]
        if entry["league"] in SEASON_RATINGS:
            groups.setdefault((entry["league"], entry["season_value"], entry["gender"]), []).append(name)
    out: Dict[str, Dict[str, Any]] = {}
    for (league, _season, _gender), members in groups.items():
        payload = source_ratings(db, members)
        if payload:
            out.update({name: {**payload, "collection": name, "league": league} for name in members})
    return out


def _schedule(archive_dir: Path, source: str) -> Optional[Dict[str, Any]]:
    path = Path(archive_dir) / source / SCHEDULE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def calendars(archive_dir: Path, db: Any, names: List[str], wanted: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """``{competition: calendar payload}`` of the NCAA conferences (#1101) and the FIBA events with a group phase being played (#1233), from the schedule the refresh keeps; none without it."""
    schedules = {source: _schedule(archive_dir, source) for source in ("ncaa", "fiba")}
    out = {}
    for name in names:
        entry, payload = wanted[name], None
        if entry["league"] == "ncaa" and schedules["ncaa"] and (entry.get("ncaa") or {}).get("conference_id"):
            payload = conference_calendar(schedules["ncaa"], entry, name, archived_scores(db[name]))
        elif entry["league"] == "fiba" and schedules["fiba"] and (entry.get("fiba") or {}).get("event"):
            payload = event_calendar(schedules["fiba"], entry, name, archived_scores(db[name]))
        if payload:
            out[name] = payload
    return out


def publish_external(archive_dir: Path, out_dir: Path, catalogue: List[Dict[str, Any]], handler: Any, sealer: Any, image_fetch: Optional[Any] = None,
                     on_section: Optional[Callable[[str, str, float, bool], None]] = None, sections_runner: Optional[Any] = None, media: Optional[Any] = None) -> Dict[str, Any]:
    """Publish the external competitions of ``catalogue`` that are in the archive; returns the manifest. With no archive the manifest is valid and empty. The images of the teams for the
    individual scouting (#1101) go out for every competition, with the bio of every source (``team_images``); ``image_fetch`` downloads the photos (none by default: ``run_web_data_ext.py`` passes the network).
    ``on_section`` and ``sections_runner`` are those of ``publish_web_data`` (#1139, #1137); ``media`` (``media_store.MediaStore``) keeps the images in the store shared with Talent (#1273)."""
    archive_dir, db = Path(archive_dir), handler.connection.client["BASKETBALL"]
    wanted = external_collections(catalogue)
    freshness: List[Dict[str, Any]] = []
    published: Dict[str, int] = {}
    for source in EXTERNAL_SOURCES:
        folder = archive_dir / source
        if not (folder / MANIFEST).is_file():
            continue
        load_archive(folder, db)
        status = _status(folder)
        count = 0
        for name, entry in wanted.items():
            if entry["league"] != source:
                continue
            db[name].delete_many({"_reliable": {"$ne": True}})          # kept in the archive, flagged; out of everything that is published
            count += db[name].count_documents({})
        published[source] = count
        freshness.append({"source": source, "state": status.get("state", "ok"), "ok": status.get("ok") is not False, **({"last_ok": status["last_ok"]} if status.get("last_ok") else {}),
                          **({"finished": status["finished"]} if status.get("finished") else {}), "games": int(status.get("games", count)), "unreliable": int(status.get("unreliable", 0)), "published": count})
    names = [name for name, entry in wanted.items() if published.get(entry["league"]) and db[name].count_documents({}) > 0]
    members = {n: conference_members(db[n], wanted[n]["ncaa"]["conference_id"]) for n in names if (wanted[n].get("ncaa") or {}).get("conference_id")}
    return publish_web_data(handler, out_dir, sealer, names, genders={n: wanted[n]["gender"] for n in names}, categories={n: _facts(wanted[n]) for n in names}, sources=freshness, members=members,
                            given={"ratings": season_ratings(db, names, wanted), "calendar": calendars(archive_dir, db, names, wanted)},
                            image_source=external_source(archive_dir, image_fetch, wanted, media), images_for=names, on_section=on_section, sections_runner=sections_runner)
