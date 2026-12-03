"""Publish the live preparation packages of the club's upcoming matches (issue #175).

``python -m src.live_prep.publisher --out <dir>`` finds the next matches of ``team_id`` in the competitions
of ``config/competitions.json`` (the catalogue), builds one encrypted package per upcoming rival and writes
``<dir>/<team_id>/<rival_id>.bpkg`` plus ``<dir>/index.json``. The workflow ``live-packages.yml`` pushes that
directory to the ``live-packages`` branch, which the app reads through raw.githubusercontent.com.
With ``"rounds": true`` (the default) it also writes, for EVERY competition kept fresh by the refresh of the archive, one compressed encrypted
bundle with the packages of all the matches of its next round (``rounds/<collection>__r<round>.bpkgz``, see ``round_packages``) and lists
them under ``rounds`` in the index (issues #286, #172); an app that predates it only reads ``packages``.
Exit code 2 when the password (``PACKAGE_PASSWORD``, >= 8 characters) or the connection is missing.
The config's ``access`` chooses how it is encrypted (issue #410, ``package_sealing``): ``legacy`` (password, what the apps in the field read)
or ``scoped`` (open to the beta with a key in the index, paid scopes for later; index v2).
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from src.utils.sources import can, source_of_collection

from .competition_info import competition_infos, fbcyl_infos, normalize_catalog, public
from .package_sealing import Sealer, as_sealer, make_sealer

DEFAULT_CONFIG = "config/package_publish.json"
MIN_PASSPHRASE = 8
INDEX_VERSION = 1
ACCESS_MODES = ("legacy", "scoped")
DEFAULT_ACCESS = {"mode": "legacy", "open": True, "monthly": False, "scopes": []}
CALENDAR_WINDOW = 30  # matches asked to the calendar per collection before picking the nearest rivals


def load_config(path: Any = DEFAULT_CONFIG, catalogue: Any = None) -> Dict[str, Any]:
    """The config of the publication. The competitions (level, gender, clubs, rules) come from the catalogue of competitions (issue #724); a ``competitions`` list inside the file
    itself (the old place) still wins, so a config written for a test or a fork keeps working."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not data.get("team_id"):
        raise ValueError("config lacks: team_id")
    access = {**DEFAULT_ACCESS, **(data.get("access") or {})}
    if access["mode"] not in ACCESS_MODES:
        raise ValueError(f"access.mode must be one of {ACCESS_MODES}")
    access = {"mode": access["mode"], "open": bool(access["open"]), "monthly": bool(access["monthly"]), "scopes": [str(s) for s in access["scopes"]]}
    return {"team_id": str(data["team_id"]), "upcoming": int(data.get("upcoming", 3)), "rounds": bool(data.get("rounds", True)), "access": access,
            "competitions": normalize_catalog(data["competitions"]) if "competitions" in data else _catalogue_competitions(catalogue)}


def _catalogue_competitions(catalogue: Any = None) -> List[Dict[str, Any]]:
    from src.services.competition_catalogue import DEFAULT_CATALOGUE, load_catalogue, package_catalog

    return package_catalog(load_catalogue(catalogue or DEFAULT_CATALOGUE))


def build_index(packages: List[Dict[str, Any]], now: Optional[str] = None, rounds: Optional[List[Dict[str, Any]]] = None,
                club_team_id: Optional[str] = None, sealer: Optional[Sealer] = None, teams: Optional[Dict[str, List[Dict[str, str]]]] = None) -> Dict[str, Any]:
    version = sealer.index_version if sealer else INDEX_VERSION
    index: Dict[str, Any] = {"v": version, "generated_at": now or datetime.now(timezone.utc).isoformat(), **(sealer.index_extra() if sealer else {}),
                             "packages": packages}
    if rounds is not None:
        index.update({"rounds": rounds, "club_team_id": club_team_id})
        if teams:
            index["teams"] = teams                    # #1105: by collection, every team of the competition (a team that rests the listed rounds can still be marked)
    return index


def _match_meta(match: Dict[str, Any]) -> Dict[str, Any]:
    return {k: match[k] for k in ("code", "start", "round", "home", "away")}


def _next_rivals(service: Any, collections: List[str], team_id: str, upcoming: int) -> List[tuple]:
    """``(collection, match)`` of the nearest match against each of the next ``upcoming`` rivals."""
    found = []
    for collection in collections:
        found += [(collection, m) for m in service.upcoming(collection, team_id, limit=CALENDAR_WINDOW)["matches"]
                  if m["status"] == "scheduled" and m.get("opponent")]
    found.sort(key=lambda item: item[1]["start"] or "")
    seen, chosen = set(), []
    for collection, match in found:
        if match["opponent"]["id"] not in seen:
            seen.add(match["opponent"]["id"])
            chosen.append((collection, match))
    return chosen[:upcoming]


# The branch is served by raw.githubusercontent.com, not by Vercel; its Git integration would otherwise try (and fail,
# the project's root directory is ``frontend``) to build it on every publish. ``frontend/vercel.json`` makes that
# directory exist and switches the branch's deployments off.
VERCEL_GUARD = {"git": {"deploymentEnabled": False}}


def _write_vercel_guard(out: Path) -> None:
    guard = out / "frontend"
    guard.mkdir(parents=True, exist_ok=True)
    (guard / "vercel.json").write_text(json.dumps(VERCEL_GUARD, indent=1), encoding="utf-8")


def _remove_stale(team_dir: Path) -> None:
    for old in team_dir.glob("*.bpkg"):
        old.unlink()


def _rules_kwargs(collection: str, competitions: Optional[Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """``rule_config`` of the collection's competition for the builder (nothing when it has none: a builder that predates it still works, #439)."""
    rules = (competitions or {}).get(collection, {}).get("rule_config")
    return {"rule_config": rules} if rules else {}


def _clubs_of(collection: str, team_id: str, competitions: Optional[Dict[str, Dict[str, Any]]]) -> List[str]:
    return list((competitions or {}).get(collection, {}).get("clubs") or [team_id])


def _nearest_rivals_by_club(service: Any, collections: List[str], team_id: str, upcoming: int,
                            competitions: Optional[Dict[str, Dict[str, Any]]]) -> List[tuple]:
    """``(club, collection, match)``: the next ``upcoming`` rivals of EACH club, looking only in the competitions it is listed for (#438)."""
    clubs = list(dict.fromkeys(c for col in collections for c in _clubs_of(col, team_id, competitions)))
    return [(club, collection, match) for club in clubs
            for collection, match in _next_rivals(service, [c for c in collections if club in _clubs_of(c, team_id, competitions)], club, upcoming)]


def publish_all(db: Any, out: Any, passphrase: Any, collections: List[str], team_id: str,
                service: Any = None, build: Optional[Callable[..., Any]] = None, upcoming: int = 3,
                errors: Optional[List[str]] = None, competitions: Optional[Dict[str, Dict[str, Any]]] = None,
                on_section: Optional[Callable[[str, str, float, bool], None]] = None) -> List[Dict[str, Any]]:
    """Write the packages and the index; a rival whose package fails is reported in ``errors`` and skipped. ``on_section("<collection> · <rival>", "package", seconds, False)`` says what each cost (#1139).

    ``competitions`` (``competition_infos``): per collection, the clubs whose rivals are prepared (``team_id`` when absent) and the
    structured data of the competition written in each entry (#438).
    """
    from src.live_prep.db_source import build_package_from_db
    from src.live_prep.roster_fetcher import fetch_rosters
    from src.services.match_schedule_service import MatchScheduleService

    sealer = as_sealer(passphrase)
    service = service or MatchScheduleService(db)
    build = build or functools.partial(build_package_from_db, roster_source=fetch_rosters)
    out = Path(out)
    chosen = _nearest_rivals_by_club(service, collections, team_id, upcoming, competitions)
    for club in dict.fromkeys([team_id] + [c for col in collections for c in _clubs_of(col, team_id, competitions)]):   # also the clubs with nothing now: no stale package stays
        (out / club).mkdir(parents=True, exist_ok=True)
        _remove_stale(out / club)
    entries: List[Dict[str, Any]] = []
    for club, collection, match in chosen:
        rival = match["opponent"]
        started = time.time()
        try:
            package = build(db, collection, club, rival["id"], competition_meta={"match": _match_meta(match)},
                            **_rules_kwargs(collection, competitions))
            envelope, extra = sealer.seal(package.dumps(), [f"club:{club}", f"competicion:{collection}"])
            content = json.dumps(envelope, separators=(",", ":"))
        except Exception as exc:  # noqa: BLE001 - one rival must not block the others
            if errors is not None:
                errors.append(f"{rival['id']} ({rival['name']}): {type(exc).__name__}: {exc}")
            continue
        finally:
            if on_section:
                on_section(f"{collection} · {rival['id']}", "package", time.time() - started, False)
        (out / club / f"{rival['id']}.bpkg").write_text(content, encoding="utf-8")
        entries.append({
            "team_id": club, "rival_id": rival["id"], "rival": rival["name"], "collection": collection,
            "match": _match_meta(match), "file": f"{club}/{rival['id']}.bpkg",
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(), "bytes": len(content.encode("utf-8")), **extra,
            **({"competition": public(competitions[collection])} if competitions and collection in competitions else {}),
        })
    _write_vercel_guard(out)
    (out / "index.json").write_text(json.dumps(build_index(entries, sealer=sealer), ensure_ascii=False, indent=1), encoding="utf-8")
    return entries


def publish_round_bundles(db: Any, out: Any, passphrase: Any, collections: List[str], team_id: str, service: Any = None,
                          build: Optional[Callable[..., Any]] = None, errors: Optional[List[str]] = None,
                          competitions: Optional[Dict[str, Dict[str, Any]]] = None, teams: Optional[Dict[str, List[Dict[str, str]]]] = None,
                          on_section: Optional[Callable[[str, str, float, bool], None]] = None) -> List[Dict[str, Any]]:
    """One bundle per round that is next in each competition (several when matches were postponed or advanced, #450); a competition that fails is reported in ``errors`` and skipped. ``teams``, when given,
    is filled with the teams of each competition's calendar (#1105); ``on_section(collection, "rounds", seconds, False)`` what each competition cost, failed or not (#1139)."""
    from src.live_prep.club_fetcher import fetch_club_name
    from src.live_prep.roster_fetcher import fetch_rosters
    from src.live_prep.round_packages import ROUNDS_DIR, build_round_packages_from_db, publish_rounds
    from src.services.match_schedule_service import MatchScheduleService

    service = service or MatchScheduleService(db)
    out = Path(out)
    for old in (out / ROUNDS_DIR).glob("*.bpkgz"):
        old.unlink()
    entries: List[Dict[str, Any]] = []
    for collection in collections:
        started = time.time()
        try:
            found = service.next_rounds(collection)
            rounds = found["rounds"]
            if not rounds:
                continue
            if teams is not None and found.get("teams"):
                teams[collection] = found["teams"]
            # the games are read ONCE for every match of every round that is next; each round then gets its own bundle (issue #450). The rosters are FEB's: a FBCYL team id is not a FEB
            # team id, and what FEB answered for it would be another team's (issue #446)
            feb_rosters = can(source_of_collection(collection), "live_rosters")
            builder = build or functools.partial(build_round_packages_from_db, roster_source=fetch_rosters if feb_rosters else None,
                                                                  club_source=fetch_club_name if feb_rosters else None)
            built = builder(db, collection, [m for r in rounds for m in r["matches"]], club_team_id=team_id,
                            **_rules_kwargs(collection, competitions))
            for r in rounds:
                codes = {m["code"] for m in r["matches"]}
                entries.append(publish_rounds(out, passphrase, collection, r["round"], [b for b in built if b["match"]["code"] in codes], team_id,
                                              competition=public(competitions[collection]) if competitions and collection in competitions else None))
        except Exception as exc:  # noqa: BLE001 - one competition must not block the others
            if errors is not None:
                errors.append(f"{collection}: {type(exc).__name__}: {exc}")
        finally:
            if on_section:
                on_section(collection, "rounds", time.time() - started, False)
    return entries


def fbcyl_round_collections(db: Any, catalogue: List[Dict[str, Any]]) -> List[str]:
    """The FBCYL collections of the catalogue whose games are in the archive, sorted: a group not scraped yet has no games to build a package from (issue #446)."""
    from src.services.competition_catalogue import fbcyl_groups

    connection = db.repository.connection
    return sorted(name for name in fbcyl_groups(catalogue) if connection.get_collection(name).find_one({}, {"_id": 1}) is not None)


def _collections(db: Any = None) -> List[str]:
    """Collections of the competitions kept fresh by the refresh of the archive (single source of truth).

    Without ``db`` (the PR config check) only the fixed groups are listed."""
    from src.services.competition_refresh import ingested_collections
    from src.services.competition_catalogue import DEFAULT_CATALOGUE, load_catalogue, package_entries

    return ingested_collections(db, package_entries(load_catalogue(DEFAULT_CATALOGUE)))


def competitions_without_phases(db: Any, entries: List[Any]) -> List[str]:
    """The competitions of ``entries`` (the active FEB ones of the catalogue, as the packages take them) whose collections are not known: a ``groups: all`` competition takes its
    phases from ``COLLECTION_META``, and with none (or none that its ``packages_groups`` keeps) there is nothing to publish for it. A single group names its own collection."""
    from src.services.competition_refresh import ingested_collections

    return [e.competition_label for e in entries if not ingested_collections(db, [e])]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build the encrypted live packages of the upcoming matches")
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--out", default="live-packages")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    try:
        sealer = make_sealer(config["access"], os.environ)
    except ValueError as exc:
        print(f"{exc} (GitHub secret)", file=sys.stderr)
        return 2
    if not os.environ.get("MONGODB_CONNECTION_STRING"):
        print("MONGODB_CONNECTION_STRING is not set (the workflow restores the archive into an ephemeral Mongo and sets it)", file=sys.stderr)
        return 2
    from src.database import MongoDBHandler

    db = MongoDBHandler()
    if not db.is_connected():
        print("No se pudo conectar a la base de datos", file=sys.stderr)
        return 2
    errors: List[str] = []
    from src.local_data.build_stats import BuildStats
    from src.scraper.fbcyl_calendar import http_rows
    from src.services.competition_catalogue import DEFAULT_CATALOGUE, fbcyl_groups, load_catalogue, package_entries
    from src.services.match_schedule_service import MatchScheduleService

    catalogue = load_catalogue(DEFAULT_CATALOGUE)
    lacking = competitions_without_phases(db, package_entries(catalogue))
    if lacking:
        # Nothing is written, so the workflow has nothing to publish and the branch keeps the previous packages: a database that has not seen a COMPLETE refresh (the metadata
        # of the phases comes from the FEB scrape) must never replace a complete publication with a reduced one.
        print("The phases of these competitions are not in COLLECTION_META, so there are no packages to build for them: " + ", ".join(lacking)
              + ". Run a complete Archive refresh (without `only`) first; the previous packages stay published.", file=sys.stderr)
        return 3
    collections = _collections(db)
    competitions = competition_infos(db, collections, config["competitions"], [config["team_id"]])
    stats = BuildStats("live-packages")
    entries = publish_all(db, args.out, sealer, collections, config["team_id"],
                          upcoming=config["upcoming"], errors=errors, competitions=competitions, on_section=stats)
    rounds: List[Dict[str, Any]] = []
    if config["rounds"]:
        # the FBCYL groups of the catalogue that are in the archive publish their rounds too (issue #446); they have no club of the staff, so no per-team packages (``publish_all``)
        groups = fbcyl_groups(catalogue)
        fbcyl = fbcyl_round_collections(db, catalogue)
        competitions = {**competitions, **fbcyl_infos({c: groups[c] for c in fbcyl}, catalogue, http_rows, [config["team_id"]])}
        teams: Dict[str, List[Dict[str, str]]] = {}
        rounds = publish_round_bundles(db, args.out, sealer, collections + fbcyl, config["team_id"], service=MatchScheduleService(db, fbcyl_groups=groups), errors=errors,
                                       competitions=competitions, teams=teams, on_section=stats)
        (Path(args.out) / "index.json").write_text(
            json.dumps(build_index(entries, rounds=rounds, club_team_id=config["team_id"], sealer=sealer, teams=teams), ensure_ascii=False, indent=1), encoding="utf-8")
    stats.finish(args.out)
    lines = [f"# Paquetes live ({len(entries)})", ""]
    lines += [f"- {e['match']['start']} · {e['rival']} · {e['bytes'] // 1024} KB" for e in entries]
    lines += ["", f"## Jornadas completas ({len(rounds)})", ""]
    lines += [f"- {r['collection']} · jornada {r['round']} · {len(r['matches'])} partidos · {r['bytes'] // 1024} KB" for r in rounds]
    lines += [f"- **Error**: {e}" for e in errors]
    text = "\n".join(lines)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
