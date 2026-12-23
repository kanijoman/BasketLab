"""What the refresh publishes for the web (#328, #640): the ``web-data`` branch, read through a static host with no server.

``index.json`` is the root (the only file that keeps its name, #1140): ``schema`` of the contract, ``v`` and ``open_key`` of the sealing (same index as the live packages), the ``sources`` and, per competition, what the
lists read of it and the file of its own manifest (``competitions/``: its ``rows`` entry (the contract of ``export``), its sections and the index of its ``reports``, ``team_reports``). ``publish_web_data`` builds and returns the
WHOLE manifest (what ``index.json`` was until schema 1) and ``split_manifest.read_logical`` rebuilds it from the files. Everything but the root is sealed by scope and named after the hash of its content and of its sealed bytes (#1393), so a file never changes in place: a client holding an older
manifest finds either the old file or a 404, never a mix. The previous publication in ``out_dir`` is the base of the next one: what did not change
keeps its bytes (sealing is random), what is no longer referenced is removed.
"""
from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from src.live_prep.package_sealing import Sealer
from src.local_data import build_cache, parallel_sections
from src.local_data.calendar_export import CalendarSource, calendar_collections, export_calendar
from src.local_data.build_cache import GAMES, HANDLER, REPOSITORY, section_versions
from src.live_prep.publisher import VERCEL_GUARD
from src.local_data.contract import SCHEMA
from src.local_data.export import export_collection
from src.local_data.images_export import Source, current_season_collections
from src.local_data.publication import remove_unreferenced, write_if_changed
from src.local_data.split_manifest import COMPETITIONS, read_logical, split_manifest
from src.local_data.report_index import IMAGES, REPORT_MODULES, REPORTS, SCOUTING, ReportIndex, previous_reports
from src.local_data.sections import section_payload
from src.local_data.team_reports import seal_file

log = logging.getLogger(__name__)
INDEX = "index.json"
CALENDAR_THREADS = 8                  # the calendars read at the same time (#1137): pages of the federations, mostly waiting
ROWS, DERIVED = "rows/", "derived/"
# The files of a competition besides its rows (#676, #684, #685): the manifest key and the folder of each (sealed for the competition, named after their hash)
SECTIONS = {"derived": DERIVED, "shots": "shots/", "rotations": "rotations/", "matches": "matches/",
            "possessions": "possessions/", "possession_csv": "possession_csv/", "lineups": "lineups/", "inout": "inout/", "consistency": "consistency/", "rival_adjusted": "rival_adjusted/",
            "assist_connections": "assist_connections/", "calendar": "calendar/", "ratings": "ratings/", "seeds": "seeds/"}
# What is not part of the build cache: the derived figures are its fingerprint, the calendar (#842) changes without a new game, so it is read on every publication, and the ratings of a whole
# season of a source (#1101) and the seeds of the ratings (#1168) depend on the games of other competitions and seasons: both come computed by the caller (``given``)
UNCACHED = {"derived", "calendar", "ratings", "seeds"}
CACHED = [s for s in SECTIONS if s not in UNCACHED]
# The parts of the database each section runs are declared next to its exporter (#1138: ``build_cache.HANDLER``, ``REPOSITORY``, ``GAMES``).
# The module that computes each section (#783): the version of the code of a section is the hash of what that module imports, so the cache recomputes only the sections whose code changed.
# A new section must be declared here (``test_build_cache_sections`` fails otherwise): without it nothing would notice a change in its exporter. ``derived`` is not cached (it is the fingerprint).
# What a version does NOT see: the rules of ``sections.section_payload`` (when a section has nothing to publish) and how files are sealed (``team_reports.seal_file``): changing them needs ``build_cache.EPOCH`` raised.
POSSESSIONS = ["src.local_data.possessions_export", *GAMES, "src.database.repository_possession", "src.database.possession_analyzer", "src.database.aggregation.fbcyl_pipeline", "src.pbp.game_possessions"]
SECTION_MODULES = {
    "shots": "src.local_data.shots_export",                                                     # reads the games' collection directly: its imports are all it depends on
    "rotations": ["src.local_data.rotations_export", *GAMES], "matches": ["src.local_data.matches_export", *HANDLER],
    "possessions": POSSESSIONS, "possession_csv": POSSESSIONS,
    "lineups": ["src.local_data.lineups_export", *GAMES], "inout": ["src.local_data.inout_export", *GAMES, "src.database.repository_inout", "src.pbp.onoff_stats"],
    "consistency": ["src.local_data.consistency_export", *HANDLER], "rival_adjusted": ["src.local_data.rival_adjusted_export", *HANDLER],
    "assist_connections": ["src.local_data.assist_connections_export", *REPOSITORY],
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _category_fields(category: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """``category``, ``age_group``, ``competition_label`` and ``group_label`` of a competition (#914, #920), when the catalogue says them: the selector of the browser groups and names the competitions with them."""
    said = category or {}
    return {**{k: said[k] for k in ("category", "age_group") if said.get(k)}, **({"competition_label": said["label"]} if said.get("label") else {}), **({"group_label": said["group_label"]} if said.get("group_label") else {})}


def _publish_rows(db: Any, collection: str, out_dir: Path, sealer: Sealer, kept: Optional[Dict[str, Any]], gender: Optional[str] = None,
                  category: Optional[Dict[str, Any]] = None, members: Optional[List[str]] = None) -> Dict[str, Any]:
    payload = export_collection(db[collection], collection)
    fields = seal_file(out_dir, f"{collection}", _json(payload), [f"competicion:{collection}"], sealer, kept, ROWS)
    return {"collection": collection, "league": payload["league"], "games": payload["games"], **({"gender": gender} if gender else {}), **_category_fields(category), **({"members": members} if members else {}), **fields}      # ``gender`` (#843): the family of the win probability; ``members`` (#1103): the teams a conference lists


def _publish_section(section: str, handler: Any, db: Any, collection: str, out_dir: Path, sealer: Sealer, kept: Optional[Dict[str, Any]],
                     members: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    return _seal_section(section, section_payload(section, handler, db, collection, members), collection, out_dir, sealer, kept)


def _seal_section(section: str, payload: Optional[Dict[str, Any]], collection: str, out_dir: Path, sealer: Sealer, kept: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if payload is None:
        return None
    fields = seal_file(out_dir, f"{collection}", _json(payload), [f"competicion:{collection}"], sealer, kept, SECTIONS[section])
    return {"collection": collection, "league": payload["league"], "games": payload.get("games", len(payload.get("teams", payload.get("players", [])))), **fields}       # rotations: ``games`` counts the teams


@dataclass
class _Read:
    """What the first pass reads of a competition (#1137): its rows and derived figures, the fingerprint of both and what the memory says of it."""
    rows: Dict[str, Any]
    derived: Optional[Dict[str, Any]]
    fingerprint: str
    remembered: Optional[Dict[str, Any]]

    @property
    def had(self) -> List[str]:
        return [s for s in (self.remembered or {}).get("sections", []) if s in CACHED]

    @property
    def same_data(self) -> bool:
        return bool(self.remembered) and self.remembered.get("fingerprint") == self.fingerprint


def _read_competition(ctx: "_Context", name: str) -> _Read:
    """The rows and the derived figures of a competition, always computed (cheap, and the fingerprint of its data, #700); what each cost goes to ``on_section``."""
    started = time.time()
    rows_entry = _publish_rows(ctx.db, name, ctx.out_dir, ctx.sealer, ctx.kept_rows.get(name), ctx.genders.get(name), ctx.categories.get(name), ctx.members.get(name))
    if ctx.on_section:
        ctx.on_section(name, "rows", time.time() - started, False)
    started = time.time()
    derived = _publish_section("derived", ctx.handler, ctx.db, name, ctx.out_dir, ctx.sealer, ctx.kept_sections["derived"].get(name))
    if ctx.on_section:
        ctx.on_section(name, "derived", time.time() - started, False)
    return _Read(rows_entry, derived, build_cache.fingerprint(rows_entry["sha256"], derived["sha256"] if derived else None, ctx.members.get(name)),
                 ctx.memory["competitions"].get(name) if ctx.trusted else None)


def _reusable(ctx: "_Context", name: str, read: _Read, section: str) -> bool:
    """A section reuses its sealed file when the data and the code of the section are those of the previous publication and, if the section had a file, that file is still there."""
    if not (read.same_data and section in ctx.versions and ((read.remembered or {}).get("versions") or {}).get(section) == ctx.versions[section]):
        return False
    kept_entry = ctx.kept_sections[section].get(name)
    return section not in read.had or bool(kept_entry and (ctx.out_dir / kept_entry["file"]).is_file())


def _publish_sections(ctx: "_Context", name: str, read: _Read) -> Dict[str, Dict[str, Any]]:
    """The entries of the files of a competition besides its rows, by section, and what to remember of it (#700, #783): a section reuses its sealed file and computes nothing when the
    fingerprint of the rows and the derived is the one of the previous publication AND the version of the code of that section (the hash of the modules it runs) is too; any other
    section comes already sealed in ``precomputed`` (by the runner of ``parallel_sections``, #945, #1137) or, without a runner, is computed here."""
    entries: Dict[str, Dict[str, Any]] = {"derived": read.derived} if read.derived else {}
    for section in CACHED:
        started = time.time()
        kept_entry = ctx.kept_sections[section].get(name)
        reuse = _reusable(ctx, name, read, section)
        if (name, section) in ctx.precomputed:
            entry = ctx.precomputed[(name, section)]                   # computed by the runner and told already
        elif reuse:
            entry = kept_entry if section in read.had else None
        else:
            entry = _publish_section(section, ctx.handler, ctx.db, name, ctx.out_dir, ctx.sealer, kept_entry, ctx.members.get(name))
        if entry:
            entries[section] = entry
        if ctx.on_section and (name, section) not in ctx.precomputed:
            ctx.on_section(name, section, time.time() - started, reuse)
    entries["_memory"] = {"fingerprint": read.fingerprint, "sections": [s for s in SECTIONS if s in entries], "versions": {s: ctx.versions[s] for s in SECTIONS if s in ctx.versions}}
    return entries


def _referenced(out_dir: Path, manifest: Dict[str, Any]) -> set:
    files = {INDEX, "frontend/vercel.json", *split_manifest(manifest)[1]}
    for entry in manifest["rows"] + [e for section in SECTIONS for e in manifest.get(section, [])]:
        files.add(entry["file"])
    for entry in manifest["reports"]:
        files.add(entry["file"])
        files.update(r["file"] for r in json.loads((out_dir / entry["file"]).read_text(encoding="utf-8"))["reports"])
    return files


@dataclass
class _Context:
    """What the competitions of ONE publication share: where it writes, what the previous publication left and the memory of the cache (#700, #783)."""
    handler: Any
    db: Any
    out_dir: Path
    sealer: Sealer
    kept_rows: Dict[str, Dict[str, Any]]
    kept_sections: Dict[str, Dict[str, Any]]
    old_reports: Dict[Any, Dict[str, Any]]
    memory: Dict[str, Any]
    trusted: bool
    versions: Dict[str, str]
    on_section: Optional[Callable[[str, str, float, bool], None]]
    scouted: set
    scouting_service: Optional[Callable[[Any], Any]]
    image_source: Optional[Source]
    imaged: set
    calendar_source: Optional[CalendarSource]
    calendar_names: set
    groups: Dict[str, str]
    genders: Dict[str, str]
    members: Dict[str, List[str]]
    categories: Dict[str, Dict[str, Any]]
    precomputed: Dict[Any, Optional[Dict[str, Any]]]
    given: Dict[str, Dict[str, Dict[str, Any]]]


def _read_calendars(ctx: _Context, names: List[str]) -> Dict[str, Optional[Dict[str, Any]]]:
    """The sealed calendar of every competition of the newest season (#842), read now and at the same time (#1137: 84 pages one after the other were a minute of every run); one that
    cannot be read keeps the previous entry (its file is still there) and, with none, publishes nothing."""
    wanted = [n for n in names if n in ctx.calendar_names] if ctx.calendar_source is not None else []

    def read(name: str):
        started = time.time()
        return export_calendar(ctx.calendar_source, ctx.handler, name, ctx.groups.get(name)), time.time() - started

    with ThreadPoolExecutor(max_workers=CALENDAR_THREADS) as pool:
        payloads = dict(zip(wanted, pool.map(read, wanted)))
    out: Dict[str, Optional[Dict[str, Any]]] = {}
    for name in wanted:
        payload, seconds = payloads[name]
        kept = ctx.kept_sections["calendar"].get(name)
        out[name] = _seal_section("calendar", payload, name, ctx.out_dir, ctx.sealer, kept)
        if out[name] is None and kept and (ctx.out_dir / kept["file"]).is_file():
            log.warning("%s: calendar unavailable, the previous one is kept", name)
            out[name] = kept
        if ctx.on_section:
            ctx.on_section(name, "calendar", seconds, False)
    return out


def _carried_over(previous: Optional[Dict[str, Any]], names: List[str], keep_others: bool):
    """What a partial refresh keeps of the previous publication: the rows, the reports and the sections of the competitions that are NOT being published now (nothing without ``keep_others``)."""
    def kept(entries: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        return {e["collection"]: e for e in entries if keep_others and e["collection"] not in names}

    before = previous or {}
    return kept(before.get("rows", [])), kept(before.get("reports", [])), {s: kept(before.get(s, [])) for s in SECTIONS}


def _publish_competition(ctx: _Context, name: str, read: _Read, calendar: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """The entries of one competition besides its rows (``_read_competition``): its sections, its calendar and what the caller computed (with ``_memory``); its report index comes after
    every competition (``_publish_reports``): the scouting reads the fingerprints of the other collections of its season."""
    entries = _publish_sections(ctx, name, read)
    if calendar:
        entries["calendar"] = calendar
    for section, payloads in ctx.given.items():                        # computed by the caller: the ratings of a whole season of a source (#1101)
        entry = _seal_section(section, payloads.get(name), name, ctx.out_dir, ctx.sealer, ctx.kept_sections[section].get(name))
        if entry:
            entries[section] = entry
    return entries


def _publish_reports(ctx: _Context, names: List[str], remembered: Dict[str, Dict[str, Any]], reports: Dict[str, Dict[str, Any]]) -> None:
    """The report index of every competition (#1134: the team reports and the scouting reuse their files when nothing they read changed), and what to remember of each."""
    index = ReportIndex(ctx.out_dir, ctx.sealer, ctx.old_reports, ctx.memory["competitions"] if ctx.trusted else {}, ctx.versions,
                        {n: remembered[n]["fingerprint"] for n in names}, ctx.on_section, ctx.members)      # read NOW: a fingerprint kept from an older run says nothing of today
    for name in names:
        reports[name], memory = index.publish(ctx.handler, name, name in ctx.scouted, ctx.scouting_service, ctx.image_source if name in ctx.imaged else None)
        remembered[name] = {**remembered[name], **memory}


def _sweep_stale(out_dir: Path, manifest: Dict[str, Any]) -> None:
    """Remove the sealed files that the manifest no longer references."""
    keep = _referenced(out_dir, manifest)
    for folder in (ROWS, *SECTIONS.values(), REPORTS, SCOUTING, IMAGES, COMPETITIONS):
        remove_unreferenced(out_dir, folder, keep)


def publish_web_data(handler: Any, out_dir: Path, sealer: Sealer, collections: Iterable[str], keep_others: bool = False,
                     on_collection: Optional[Callable[[str], None]] = None, scouting: Optional[Iterable[str]] = None,
                     scouting_service: Optional[Callable[[Any], Any]] = None, on_section: Optional[Callable[[str, str, float, bool], None]] = None,
                     image_source: Optional[Source] = None, calendar_source: Optional[CalendarSource] = None,
                     fbcyl_groups: Optional[Dict[str, str]] = None, genders: Optional[Dict[str, str]] = None, categories: Optional[Dict[str, Dict[str, Any]]] = None, members: Optional[Dict[str, List[str]]] = None,
                     sections_runner: Optional[parallel_sections.Runner] = None, sources: Optional[List[Dict[str, Any]]] = None,
                     given: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None, images_for: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Write the artifacts of ``collections`` and the manifest (returned). With ``keep_others`` the competitions of the previous publication that are
    not in ``collections`` stay as they were (a partial refresh); otherwise the directory mirrors ``collections``. ``scouting`` lists the
    collections whose teams also get their full scouting by scope (``scouting_export``; ``scouting_service`` builds the service, for tests). A competition that has not
    changed since the previous publication (``build_cache``) reuses its sealed files; ``image_source`` (the FEB, or a fake) makes the competitions of the newest season publish the crest and the photos of their teams (#717); ``on_section(competition, section, seconds, reused)`` says what each one cost (#700); ``calendar_source`` (the federations, or a fake) makes the competitions of the newest season publish their calendar (#842; ``fbcyl_groups`` maps a FBCYL competition to its ESB group), always read again; ``genders`` (``competition_gender.competition_genders``) puts the ``F``/``M`` of each competition in its rows entry (#843); ``sections_runner`` (``parallel_sections.in_processes``) computes first, in parallel, every section that will be computed: its code or its data changed (#945, #1137); ``sources`` (the publication of the external sources, #884) puts the freshness of each in the manifest; ``given`` (``{section: {competition: payload}}``) are sections the caller computed (the ratings of a whole season of a source, #1101)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = list(collections)
    previous = read_logical(out_dir)                                    # whole, from the root and the manifests of the competitions (or the old one-file manifest: nothing is sealed again for it, #1140)
    rows, reports, sections = _carried_over(previous, names, keep_others)
    memory = build_cache.load(out_dir)
    trusted = memory["epoch"] == build_cache.EPOCH                       # another epoch, or the old format with one version for all the code: compute everything once
    ctx = _Context(handler=handler, db=handler.connection.client["BASKETBALL"], out_dir=out_dir, sealer=sealer,
                   kept_rows={e["collection"]: e for e in (previous or {}).get("rows", [])},
                   kept_sections={s: {e["collection"]: e for e in (previous or {}).get(s, [])} for s in SECTIONS},
                   old_reports=previous_reports(out_dir, previous), memory=memory, trusted=trusted, versions=section_versions({**SECTION_MODULES, **REPORT_MODULES}),
                   on_section=on_section, scouted=set(scouting or []), scouting_service=scouting_service, image_source=image_source,
                   imaged=(set(images_for) if images_for is not None else current_season_collections(names)) if image_source is not None else set(),
                   calendar_source=calendar_source, calendar_names=calendar_collections(names, fbcyl_groups or {}) if calendar_source is not None else set(), groups=fbcyl_groups or {}, genders=genders or {}, categories=categories or {},
                   members={n: list(m) for n, m in (members or {}).items() if m},      # an empty list is no filter, as the rows entry says (review of #1246)
                   precomputed={}, given=given or {})
    read = {name: _read_competition(ctx, name) for name in names}       # the fingerprints first (#1137): every section that will be computed is known before any is
    if sections_runner is not None:
        tasks = [(name, section) for name in names for section in CACHED if not _reusable(ctx, name, read[name], section)]
        ctx.precomputed = parallel_sections.precompute(tasks, sections_runner, lambda task, payload: _seal_section(task[1], payload, task[0], out_dir, sealer, ctx.kept_sections[task[1]].get(task[0])), on_section, ctx.members)
    calendars = _read_calendars(ctx, names)
    remembered = {k: v for k, v in memory["competitions"].items() if trusted and keep_others and k not in names}
    for name in names:
        rows[name] = read[name].rows
        entries = _publish_competition(ctx, name, read[name], calendars.get(name))
        remembered[name] = entries.pop("_memory")
        for section, entry in entries.items():
            sections[section][name] = entry
        if on_collection:
            on_collection(name)
    _publish_reports(ctx, names, remembered, reports)
    manifest = {"schema": SCHEMA, "v": sealer.index_version, **sealer.index_extra(), **({"sources": sources} if sources is not None else {}),
                "rows": [rows[n] for n in sorted(rows)], **{s: [sections[s][n] for n in sorted(sections[s])] for s in SECTIONS},
                "reports": [reports[n] for n in sorted(reports)]}
    write_if_changed(out_dir / "frontend" / "vercel.json", json.dumps(VERCEL_GUARD, indent=1).encode("utf-8"))
    root, competitions = split_manifest(manifest)                      # #1140: a small root and one manifest per competition (the whole one is what this returns)
    for file, data in competitions.items():
        write_if_changed(out_dir / file, data)
    write_if_changed(out_dir / INDEX, (_json(root) + "\n").encode("utf-8"))
    write_if_changed(out_dir / build_cache.CACHE, build_cache.save(out_dir, remembered))
    _sweep_stale(out_dir, manifest)
    return manifest
