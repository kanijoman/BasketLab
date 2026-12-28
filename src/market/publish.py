"""The Talent publication (B2, #878): one sealed file per competition and season, and a manifest of its own.

A competition's file holds ONE ROW PER PLAYER, TEAM AND COMPETITION (``season_rows`` and the modules around it); competitions are never mixed (``competitions``). The file is sealed for the
``talent`` scope, whose key only the clubs with access and the administrator get (``access``, #1375), and for the open one while the beta is open, with the same sealing as the rest of the web
(``team_reports.seal_file``): a name is always the same bytes, so a file never changes in place, and an unchanged competition keeps its file (sealing is random, rewriting it would invalidate every
cache). ``index.json`` is the only file that keeps its name.

The branch carries ``frontend/vercel.json`` (the same guard as ``web-data``): the Vercel projects of the repository build every branch and this one has no project, so the folder exists and its deployments are off.

It is published in its own branch by its own workflow (``talent-data.yml``): two writers on the branch of ``web-data`` would race, and a failure of this one must not stop that one.
What costs here is the export of every collection; the output is deterministic, so a run with no new game rewrites nothing. A cache of the export per competition (as ``build_cache`` does for
``web-data``) is the next step if the run gets long.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Set

from src.live_prep.publisher import VERCEL_GUARD
from src.local_data.export import export_collection
from src.local_data.publication import read_manifest, remove_unreferenced, write_if_changed
from src.local_data.team_reports import seal_file
from src.market.access import SCOPE, talent_sealer
from src.market.advanced import add_advanced, team_context
from src.market.competitions import EXTERNAL_TALENT, CompetitionSeason, competitions_of
from src.market.contract import TALENT_SCHEMA
from src.market.equivalence_publish import build_document
from src.market.formation_publish import build_document as build_formation
from src.market.review_queue import review_queue
from src.market.person_ids import decisions_with_one_id, feb_ids, rows_with_one_id
from src.market.person_links import person_links
from src.market.persons_publish import seal_persons
from src.market.photos_publish import seal_photos
from src.market.profile import add_profiles
from src.market.season_rows import attach_bio, season_player_rows
from src.market.zones import ZONE_ORDER, competition_zones
from src.services.competition_category import category_facts, category_of_competition

INDEX = "index.json"
IDENTITIES = "identities"
EQUIVALENCES = "equivalences"
FORMATION = "formation"
REVIEW = "review"
LINKS = "links"
PERSONS = "persons"
PHOTOS = "photos"
SUBDIR = "players/"
FORMAT = 1


def _norm(text: str) -> str:
    from src.scraper.schedule_client import normalize_name

    return normalize_name(text)


def _category(facts: Mapping[str, Any]) -> Dict[str, Any]:
    """``category``, ``age_group`` and ``competition_label`` (the name people read) when the catalogue says them (#914)."""
    return {**{k: facts[k] for k in ("category", "age_group") if facts.get(k)}, **({"competition_label": facts["label"]} if facts.get("label") else {})}


def _attributes(competition: CompetitionSeason, catalogue: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Gender and level from the catalogue: the entry of the competition (FEB) or of its category and territory (FBCYL). What the catalogue does not say is left out, never guessed."""
    if competition.league == "fbcyl":
        key = competition.key.split("|")[1]
        entry = next((e for e in catalogue if e.get("league") == "fbcyl" and f"{e['fbcyl']['category']}-{e['fbcyl'].get('territory', '0')}" == key), None)
        gender = ((entry or {}).get("fbcyl") or {}).get("gender")
        return {**({"gender": gender} if gender in ("F", "M") else {}), **_category(category_facts(entry) if entry else {})}
    if competition.league in EXTERNAL_TALENT:                 # #1330: the entry of the catalogue that is this competition (its conferences share gender and division)
        entry = next((e for e in catalogue if e.get("league") == competition.league and f"{e['league']}|{_norm(e['competition'])}|{e['season_value']}" == competition.key), None)
        facts = {k: v for k, v in (category_facts(entry) if entry else {}).items() if not (k == "label" and competition.league == "ncaa")}          # the label of an NCAA entry names ONE conference, the competition is the whole division
        return {**({"gender": entry["gender"]} if (entry or {}).get("gender") in ("F", "M") else {}), **_category(facts)}
    from src.services.competition_catalogue import package_catalog

    chosen = next((c for c in package_catalog([dict(e, packages=e.get("packages", True)) for e in catalogue if e.get("league", "feb") == "feb"])
                   if _norm(c["competition"]) == _norm(competition.competition)), None) or {}
    out: Dict[str, Any] = {}
    if chosen.get("gender") in ("F", "M"):
        out["gender"] = chosen["gender"]
    if isinstance(chosen.get("level"), int):
        out["level"] = chosen["level"]
    return {**out, **_category(category_of_competition(competition.competition, catalogue))}


def _metas(connection: Any, names: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    docs = connection.get_collection("COLLECTION_META").find({"_id": {"$in": list(names)}})
    return {d["_id"]: d for d in docs}


def competition_rows(connection: Any, members: Sequence[Any], roster_rows: Iterable[Mapping[str, Any]], season: str, external_bio: Optional[Mapping[str, Any]] = None,
                     links: Optional[Mapping[str, str]] = None, decisions: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[Dict[str, Any]]:
    """The rows of one competition and season: totals, bio, advanced figures in the context of each team, and rates, role and percentiles of the whole competition."""
    parts = []
    for member in members:
        parts.append((member.group, export_collection(connection.get_collection(member.collection), member.collection, played_only=False)))      # with the players of no minutes: the games the box did not record are counted (#1182)
    rows = season_player_rows(parts, links)
    rows = attach_bio(rows, roster_rows, season, external=external_bio, linked=links, decisions=decisions)
    rows = add_advanced(rows, team_context(r for _, payload in parts for r in payload["team_rows"]))
    return add_profiles(rows)


def _zones_file(out_dir: Path, sealer: Any, connection: Any, competition: CompetitionSeason, members: Sequence[Any], kept: Optional[Dict[str, Any]], links: Mapping[str, str]) -> Optional[Dict[str, Any]]:
    """The sealed shots-by-zone file of a competition and season (#994, ``zones.py``) apart from the rows, so the search never downloads it; ``None`` when no shot is known."""
    table = competition_zones(connection, [m.collection for m in members], links)
    if not any(table["league"]):
        return None
    plain = json.dumps({"format": FORMAT, "zones": list(ZONE_ORDER), **table}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return seal_file(out_dir, f"{competition.key}|zones", plain, [SCOPE], sealer, kept, SUBDIR)


def _with_profile(rows_by_key: Mapping[str, List[Dict[str, Any]]]) -> Set[str]:
    """The persons with published rows, of their own or linked to them."""
    return {row[who] for rows in rows_by_key.values() for row in rows for who in ("person_id", "linked_to") if row.get(who)}


def _identities(out_dir: Path, sealer: Any, kept: Optional[Dict[str, Any]], rows_by_key: Mapping[str, List[Dict[str, Any]]], known: Mapping[str, str]) -> Optional[Dict[str, Any]]:
    """The sealed ``identities`` file (#996): ``links`` (the id of another source, or another id of FEB (#1407, ``known``), to the FEB id of the rows) and ``by_feb`` (the competitions of the other sources that hold
    rows of each FEB person), only for the persons with a profile (``_with_profile``); ``None`` when there is none."""
    published = _with_profile(rows_by_key)
    links: Dict[str, str] = {pid: person for pid, person in feb_ids(known).items() if person in published}
    by_feb: Dict[str, List[str]] = {}
    for key in sorted(rows_by_key):
        for row in rows_by_key[key]:
            if row.get("linked_to"):
                links[row["person_id"]] = row["linked_to"]
                if key not in by_feb.setdefault(row["linked_to"], []):
                    by_feb[row["linked_to"]].append(key)
    if not links:
        return None
    plain = json.dumps({"format": FORMAT, "links": links, "by_feb": by_feb}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return seal_file(out_dir, IDENTITIES, plain, [SCOPE], sealer, kept, SUBDIR)


def _modelled(out_dir: Path, sealer: Any, name: str, builder: Callable[..., Optional[Dict[str, Any]]], kept: Optional[Dict[str, Any]], rows_by_key: Mapping[str, List[Dict[str, Any]]],
              entries: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """A sealed document fitted on the rows just published (``builder(rows, competitions)``) with its ``usable`` and ``sexes`` for the manifest; ``None`` when there is nothing to publish."""
    rows = [{**row, "comp": key} for key, group in rows_by_key.items() for row in group]
    document = builder(rows, {e["key"]: e for e in entries})
    if not document:
        return None
    plain = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return {**seal_file(out_dir, name, plain, [SCOPE], sealer, kept, SUBDIR), "usable": document["usable"], "sexes": sorted(document["sexes"])}


def _equivalences(out_dir: Path, sealer: Any, kept: Optional[Dict[str, Any]], rows_by_key: Mapping[str, List[Dict[str, Any]]], entries: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The sealed ``equivalences`` file (#891, E1c): the graph of levels between the senior competitions of FEB (``equivalence_publish``); ``None`` when no sex has a graph."""
    return _modelled(out_dir, sealer, EQUIVALENCES, build_document, kept, rows_by_key, entries)


def _formation(out_dir: Path, sealer: Any, kept: Optional[Dict[str, Any]], rows_by_key: Mapping[str, List[Dict[str, Any]]], entries: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The sealed ``formation`` file (#893, E3b): the index of the formation (``formation_publish``); ``None`` without formation, graph or players who made it to the senior game."""
    return _modelled(out_dir, sealer, FORMATION, build_formation, kept, rows_by_key, entries)


def _dated(rows_by_key: Mapping[str, List[Dict[str, Any]]], entries: Sequence[Mapping[str, Any]]) -> Iterator[Dict[str, Any]]:
    """The published rows with their season and their competition, as people read them: a row does not say them, its entry of the manifest does."""
    heads = {e["key"]: {"season": str(e["season"]), "season_label": e["season_label"], "competition": e.get("competition_label") or e["competition"]} for e in entries}
    return ({**row, **heads[key]} for key, group in rows_by_key.items() for row in group)


def review_document(rows_by_key: Mapping[str, List[Dict[str, Any]]], entries: Sequence[Mapping[str, Any]], review_links: Mapping[str, Any], roster: Iterable[Mapping[str, Any]] = ()) -> Optional[Dict[str, Any]]:
    """What the staff has still to decide, and what it decided, with their candidates (#980, ``review_queue``, read-only)."""
    return review_queue(review_links, _dated(rows_by_key, entries), roster)


def links_document(rows_by_key: Mapping[str, List[Dict[str, Any]]], entries: Sequence[Mapping[str, Any]], review_links: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """The links of each person with a profile, for the staff to take one back (#1413, ``person_links``)."""
    return person_links(review_links, _dated(rows_by_key, entries), _with_profile(rows_by_key))


def _for_the_staff(out_dir: Path, sealer: Any, name: str, kept: Optional[Dict[str, Any]], document: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The sealed ``review`` or ``links`` file; ``None`` when there is nothing to say."""
    if not document:
        return None
    plain = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return seal_file(out_dir, name, plain, [SCOPE], sealer, kept, SUBDIR)


OnSection = Optional[Callable[[str, str, float, bool], None]]


def _timed(on_section: OnSection, name: str, section: str, work: Callable[[], Any]) -> Any:
    """``work()``, telling ``on_section`` what it cost (#1139: the same instrumentation as ``web-data``)."""
    started = time.time()
    result = work()
    if on_section:
        on_section(name, section, time.time() - started, False)
    return result


def publish_talent_data(connection: Any, out_dir: Any, sealer: Any, names: Iterable[str], catalogue: Sequence[Mapping[str, Any]],
                        roster_rows: Iterable[Mapping[str, Any]] = (), external_bio: Optional[Mapping[str, Any]] = None, links: Optional[Mapping[str, str]] = None, decisions: Optional[Mapping[str, Mapping[str, Any]]] = None, on_competition: Optional[Callable[[CompetitionSeason, int, int], None]] = None,
                        on_unknown: Optional[Callable[[List[str]], None]] = None, on_section: OnSection = None, on_rows: Optional[Callable[[Dict[str, List[Dict[str, Any]]]], None]] = None,
                        on_photos: Optional[Callable[[List[str], Dict[str, Any], Dict[str, List[str]]], None]] = None,
                        sources: Optional[List[Dict[str, Any]]] = None, images: Optional[Any] = None, review_links: Optional[Mapping[str, Any]] = None,
                        clubs: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Write the sealed file of every competition and season of ``names`` and ``index.json`` (returned). Files that are no longer referenced are removed.

    ``roster_rows`` are the rows of ``roster_sweep`` (all seasons); ``external_bio`` the bio the linked external players lend to FEB persons (``external_bio``, #979); ``decisions`` the staff overrides of the bio (``bio_decisions``, #1027); ``links`` the ``linked`` identity links ``{id: FEB person id}``: of FBCYL and the other sources (#996: the rows say ``linked_to``, inherit the FEB bio, and ``identities`` says who is who) and of the FEB persons with several ids (#1407: the rows, the zones, the rosters and the decisions are of the one that stays); ``on_competition(competition, players, files)`` reports progress; ``on_unknown`` gets the collections that say neither
    their competition nor their season (they are left out, never guessed); ``on_rows({competition key: rows})`` gets the published rows of every competition (the coverage report of the bio, #1314, reads them with no other source); ``on_photos(expected, photos, missing)`` who should have an external photo, who has it published and whose candidate URLs could not be had (with a store of images only, #1314); ``on_section(name, part, seconds, reused)`` what the rows and zones of each competition and each model of all of them cost (#1139); ``sources`` the freshness of the archive it publishes from (#1251, ``archive_freshness``: none when it is not known); ``images`` (an ``images_source.Source`` with the store of images, #1273) publishes the photo of the persons whose most recent source is an external one (#1274, ``photos_publish``);
    ``review_links`` the documents ``links/<source>.json`` with the decisions of the staff (``review_queue.read_review_links``), from which the queue (#980) and the links of each person (#1413) are written; ``clubs`` the ids of the clubs with access (#1375, ``access``; ``None``: the ones of the previous publication)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = links or {}
    roster, decisions = rows_with_one_id(roster_rows, links), decisions_with_one_id(decisions or {}, links)
    names = list(names)
    found, unknown = competitions_of(names, _metas(connection, names), catalogue)
    if unknown and on_unknown:
        on_unknown(unknown)
    previous = read_manifest(out_dir / INDEX, TALENT_SCHEMA) or {}
    kept = {e["key"]: e for e in previous.get("competitions", [])}
    sealer = talent_sealer(sealer, clubs, previous)
    entries = []
    rows_by_key: Dict[str, List[Dict[str, Any]]] = {}
    for competition, members in found.items():
        head = {"key": competition.key, "league": competition.league, "competition": competition.competition, "season": competition.season, "season_label": competition.season_label,
                "groups": sorted({m.group for m in members}), **_attributes(competition, catalogue)}

        def sealed_rows():
            rows = competition_rows(connection, members, roster, competition.season, external_bio, links, decisions)
            plain = json.dumps({"format": FORMAT, "competition": head, "rows": rows}, ensure_ascii=False, separators=(",", ":"), sort_keys=True, default=str)
            return rows, seal_file(out_dir, competition.key, plain, [SCOPE], sealer, kept.get(competition.key), SUBDIR)

        rows, fields = _timed(on_section, competition.key, "rows", sealed_rows)
        zones = _timed(on_section, competition.key, "zones", lambda: _zones_file(out_dir, sealer, connection, competition, members, (kept.get(competition.key) or {}).get("zones"), links))
        entries.append({**head, "players": len(rows), **fields, **({"zones": zones} if zones else {})})
        rows_by_key[competition.key] = rows
        if on_competition:
            on_competition(competition, len(rows), len(members))
    if on_rows:
        on_rows(rows_by_key)
    identities = _timed(on_section, "talent", IDENTITIES, lambda: _identities(out_dir, sealer, previous.get(IDENTITIES), rows_by_key, links))
    equivalences = _timed(on_section, "talent", EQUIVALENCES, lambda: _equivalences(out_dir, sealer, previous.get(EQUIVALENCES), rows_by_key, entries))
    formation = _timed(on_section, "talent", FORMATION, lambda: _formation(out_dir, sealer, previous.get(FORMATION), rows_by_key, entries))
    review = _timed(on_section, "talent", REVIEW, lambda: _for_the_staff(out_dir, sealer, REVIEW, previous.get(REVIEW), review_document(rows_by_key, entries, review_links or {}, roster)))
    staff_links = _timed(on_section, "talent", LINKS, lambda: _for_the_staff(out_dir, sealer, LINKS, previous.get(LINKS), links_document(rows_by_key, entries, review_links or {})))
    persons = _timed(on_section, "talent", PERSONS, lambda: seal_persons(out_dir, sealer, SCOPE, SUBDIR, previous.get(PERSONS), rows_by_key))     # #1141
    feb_persons = {str(r.get("linked_to") or r["person_id"]) for rows in rows_by_key.values() for r in rows} if images is not None else set()
    photos = _timed(on_section, "talent", PHOTOS, lambda: seal_photos(out_dir, sealer, SCOPE, SUBDIR, previous.get(PHOTOS), {p for p in feb_persons if p.startswith("feb:")},
                                                                      roster, external_bio or {}, images, on_result=on_photos)) if images is not None else None
    manifest = {"schema": TALENT_SCHEMA, "kind": "talent", "v": sealer.index_version, **sealer.index_extra(), "competitions": entries, **({"identities": identities} if identities else {}),
                **({"equivalences": equivalences} if equivalences else {}), **({"formation": formation} if formation else {}),
                **({"persons": persons} if persons else {}), **({"photos": photos} if photos else {}), **({"review": review} if review else {}), **({"links": staff_links} if staff_links else {}),
                **({"sources": sources} if sources else {})}
    write_if_changed(out_dir / "frontend" / "vercel.json", json.dumps(VERCEL_GUARD, indent=1).encode("utf-8"))      # Vercel builds every branch: this one is data, not a project (#906 regression)
    write_if_changed(out_dir / INDEX, (json.dumps(manifest, ensure_ascii=False, separators=(",", ":"), default=str) + "\n").encode("utf-8"))
    referenced = {e["file"] for e in entries} | {e["zones"]["file"] for e in entries if e.get("zones")} | {part["file"] for part in (identities, equivalences, formation, review, staff_links) if part} | \
        {f["file"] for part in (persons, photos) if part for f in part["files"]}
    remove_unreferenced(out_dir, SUBDIR, referenced)
    return manifest
