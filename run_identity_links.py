"""Link the players of an external source to the persons of FEB (#885): ``python run_identity_links.py --ext DIR [--source fiba]`` or ``--source fbcyl --archive DIR --ext DIR`` (#978).

Reads the games of ``DIR/<source>/*.jsonl.gz`` (the archive of the external sources, ``basketlab-archive-ext``) and the FEB rosters of ``DIR/rosters/`` (``run_roster_sweep.py``), links them by date of birth and
name (``src/market/identity_link``) and writes ``DIR/links/<source>.json``: the links sorted, no timestamp, so a repeated run changes no byte. Prints how many are linked and how many go to review.

NCAA (#1293): ``--source ncaa --ext DIR`` links the rosters of ESPN (``DIR/ncaa-rosters/``: year of college and birth country) to the FEB persons (``DIR/rosters/``; with ``--archive`` the sex of their
competitions too) by name, country, age by year of college and continuity of seasons, ALWAYS to ``review``: the staff confirms (#980 is deferred), so nobody is ``linked``.

FBCYL has no date of birth: its games and the FEB ones come from ``--archive`` (the private ``basketlab-archive``), the sex of the FEB competitions and the category of the FBCYL ones from the catalogue
(``--catalogue``) and the full name and birth of the FEB persons from ``DIR/rosters/``; the link is by name key, sex, category and the club or the full name with a birth that fits.
"""
import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


def _archive_games(folder: Path, fbcyl: bool) -> Iterator[Dict[str, Any]]:
    """The games of the archive of FEB and FBCYL: the collections ``FBCYL_*`` (``fbcyl``) or all the others, each game with the collection that holds it (``_collection``), which says its competition (#1406)."""
    from src.local_data.archive import collection_of

    for path in sorted(folder.glob("*.jsonl.gz")):
        if path.name.startswith("COLLECTION_META") or path.name.startswith("FBCYL_") != fbcyl:
            continue
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield {**json.loads(line), "_collection": collection_of(path.name)}


def main(argv: Optional[List[str]] = None) -> int:
    from src.market.external_bio import read_games as _games
    from src.market.feb_persons import feb_competitions, feb_persons
    from src.market.identity_link import external_players, link_players
    from src.market.identity_link_fbcyl import fbcyl_age_groups, fbcyl_players, link_fbcyl
    from src.market.identity_link_ncaa import link_ncaa, ncaa_players, with_roster_facts
    from src.market.roster_store import read_rosters
    from src.services.competition_catalogue import DEFAULT_CATALOGUE

    parser = argparse.ArgumentParser(description="Link the players of an external source to FEB")
    parser.add_argument("--ext", required=True, help="folder of the external archive (it has <source>/ and rosters/)")
    parser.add_argument("--source", default="fiba")
    parser.add_argument("--archive", help="folder of the archive of FEB and FBCYL (for --source fbcyl; with --source ncaa it gives the sex of the FEB persons)")
    parser.add_argument("--catalogue", default=DEFAULT_CATALOGUE, help="the catalogue of competitions (sex of the FEB ones, category of the FBCYL ones)")
    parser.add_argument("--audit", help="write the audit of the run (changes against the previous links, FEB ids that look like one person, what happened to the staff decisions, #1315) to this file")
    args = parser.parse_args(argv)
    root = Path(args.ext)
    if args.source == "fbcyl":
        if not args.archive or not Path(args.archive).is_dir():
            print("--source fbcyl needs --archive with the games of FEB and FBCYL")
            return 1
        folder, catalogue = Path(args.archive), json.loads(Path(args.catalogue).read_text(encoding="utf-8"))["competitions"]
        persons = feb_persons(_archive_games(folder, False), rosters=read_rosters(root / "rosters"), competitions=feb_competitions(catalogue))
        links = link_fbcyl(persons, fbcyl_players(_archive_games(folder, True), fbcyl_age_groups(catalogue)))
    elif args.source == "ncaa":
        rows = read_rosters(root / "ncaa-rosters")
        if not rows:
            print(f"no rosters of the NCAA in {root / 'ncaa-rosters'} (run_ncaa_roster_sweep.py)")
            return 1
        feb_rows = read_rosters(root / "rosters")
        games, competitions = (), None
        if args.archive and Path(args.archive).is_dir():
            games = _archive_games(Path(args.archive), False)
            competitions = feb_competitions(json.loads(Path(args.catalogue).read_text(encoding="utf-8"))["competitions"])
        links = link_ncaa(with_roster_facts(feb_persons(games, rosters=feb_rows, competitions=competitions), feb_rows), ncaa_players(rows))
    elif not (root / args.source).is_dir():
        print(f"no archive of {args.source} in {root}")
        return 1
    else:
        links = link_players(read_rosters(root / "rosters"), external_players(_games(root / args.source)))
    from src.market.link_audit import dump_audit
    from src.market.link_run import settle

    games = _archive_games(Path(args.archive), False) if args.archive and Path(args.archive).is_dir() else ()
    try:
        document, report = settle(root, args.source, links, games)
    except ValueError as error:
        print(f"decisions/links.json: {error}", file=sys.stderr)
        return 2
    if args.audit:
        Path(args.audit).write_text(dump_audit(report), encoding="utf-8")
    out = root / "links"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{args.source}.json"
    text = json.dumps({"format": 1, "source": args.source, **document}, ensure_ascii=False, indent=1) + "\n"
    if not target.is_file() or target.read_text(encoding="utf-8") != text:
        target.write_text(text, encoding="utf-8")
    print(f"{args.source}: {sum(1 for l in document['links'] if l['status'] == 'linked')} linked, {sum(1 for l in document['links'] if l['status'] == 'review')} to review")
    if report["alerts"] or report["aliases"] or report["decisions"]["orphans"] or report["decisions"]["invalidated"]:
        print(f"audit: {report['alerts']} links lost their state, {len(report['aliases'])} FEB alias groups, {len(report['decisions']['orphans'])} orphan and {len(report['decisions']['invalidated'])} invalidated decisions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
