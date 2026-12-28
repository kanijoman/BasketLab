"""Link the players of an external source to the persons of FEB (#885): ``python run_identity_links.py --ext DIR --source fiba|acb|fbcyl|ncaa|feb [--archive DIR]``.

Writes ``DIR/links/<source>.json`` with the decisions of the staff on top (``DIR/decisions/links.json``, #1315): the links sorted, no timestamp, so a repeated run changes no byte. Prints how many are linked and how
many go to review. ``DIR`` is the archive of the external sources (``basketlab-archive-ext``): its ``rosters/`` are the ones of FEB (``run_roster_sweep.py``) and its ``players/`` the pages of who is on none
(``run_player_sweep.py``). ``--archive`` is the archive of FEB and FBCYL.

``feb`` (#1407) goes first: the ids of FEB that are one person, from the games of ``--archive`` and the rosters (``src/market/identity_link_feb``). The other sources read ``links/feb.json`` and see each person of FEB
once; without the file each id is a person.
``fiba`` and ``acb``: the games of ``DIR/<source>/*.jsonl.gz``, by date of birth and name (``src/market/identity_link``).
``fbcyl`` (#978) has no date of birth: its games and the ones of FEB come from ``--archive`` and the sex and the category of their competitions from the catalogue (``--catalogue``); by name key, sex, category and the
club or the full name with a birth that fits (``src/market/identity_link_fbcyl``).
``ncaa`` (#1293): the rosters of ESPN (``DIR/ncaa-rosters/``: year of college and birth country) by name, country, age and continuity of seasons; with ``--archive``, the sex of the competitions too
(``src/market/identity_link_ncaa``).
"""
import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

Links = List[Dict[str, Any]]
Found = Tuple[Links, Dict[str, str]]        # the links and the names of the persons of FEB, which the review queue needs of who is only in the boxes (#1410)


class NoData(Exception):
    """The folders of the run do not have what the source needs."""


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


def _archive(args: argparse.Namespace) -> Path:
    if not args.archive or not Path(args.archive).is_dir():
        raise NoData(f"--source {args.source} needs --archive with the games of FEB and FBCYL")
    return Path(args.archive)


def _catalogue(args: argparse.Namespace) -> List[Dict[str, Any]]:
    return json.loads(Path(args.catalogue).read_text(encoding="utf-8"))["competitions"]


def _rosters(root: Path, ids: Mapping[str, str]) -> List[Dict[str, Any]]:
    from src.market.person_ids import rows_with_one_id
    from src.market.roster_store import read_people

    return rows_with_one_id(read_people(root), ids)


def _feb_persons(args: argparse.Namespace, games: Iterable[Dict[str, Any]], rosters: List[Dict[str, Any]], ids: Mapping[str, str]) -> Dict[str, Dict[str, List[Any]]]:
    from src.market.feb_persons import feb_competitions, feb_persons

    return feb_persons(games, rosters=rosters, competitions=feb_competitions(_catalogue(args)), ids=ids)


def _by_birth(args: argparse.Namespace, root: Path, ids: Mapping[str, str]) -> Found:
    from src.market.external_bio import read_games
    from src.market.identity_link import external_players, link_players

    if not (root / args.source).is_dir():
        raise NoData(f"no archive of {args.source} in {root}")
    return link_players(_rosters(root, ids), external_players(read_games(root / args.source))), {}         # its persons are the ones of the rosters


def _fbcyl(args: argparse.Namespace, root: Path, ids: Mapping[str, str]) -> Found:
    from src.market.feb_persons import written_names
    from src.market.identity_link_fbcyl import fbcyl_age_groups, fbcyl_players, link_fbcyl

    folder = _archive(args)
    persons = _feb_persons(args, _archive_games(folder, False), _rosters(root, ids), ids)
    return link_fbcyl(persons, fbcyl_players(_archive_games(folder, True), fbcyl_age_groups(_catalogue(args)))), written_names(persons)


def _ncaa(args: argparse.Namespace, root: Path, ids: Mapping[str, str]) -> Found:
    from src.market.feb_persons import written_names
    from src.market.identity_link_ncaa import link_ncaa, ncaa_players, with_roster_facts
    from src.market.roster_store import read_rosters

    players = read_rosters(root / "ncaa-rosters")
    if not players:
        raise NoData(f"no rosters of the NCAA in {root / 'ncaa-rosters'} (run_ncaa_roster_sweep.py)")
    games = _archive_games(_archive(args), False) if args.archive else ()
    rosters = _rosters(root, ids)
    persons = _feb_persons(args, games, rosters, ids)
    return link_ncaa(with_roster_facts(persons, rosters), ncaa_players(players)), written_names(persons)


def _run(args: argparse.Namespace, root: Path, decisions: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    from src.market.external_bio import read_person_links
    from src.market.link_run import settle, settle_feb

    if args.source == "feb":
        return settle_feb(root, _archive_games(_archive(args), False), decisions)
    links, names = {"fbcyl": _fbcyl, "ncaa": _ncaa}.get(args.source, _by_birth)(args, root, read_person_links(root, "feb"))
    return settle(root, args.source, links, decisions, names)


def _write(root: Path, source: str, document: Mapping[str, Any]) -> None:
    target = root / "links" / f"{source}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"format": 1, "source": source, **document}, ensure_ascii=False, indent=1) + "\n"
    if not target.is_file() or target.read_text(encoding="utf-8") != text:
        target.write_text(text, encoding="utf-8")


def _parser() -> argparse.ArgumentParser:
    from src.services.competition_catalogue import DEFAULT_CATALOGUE

    parser = argparse.ArgumentParser(description="Link the players of an external source to FEB")
    parser.add_argument("--ext", required=True, help="folder of the external archive (it has <source>/ and rosters/)")
    parser.add_argument("--source", default="fiba", help="fiba, acb, fbcyl, ncaa or feb (its ids that are one person: before the others)")
    parser.add_argument("--archive", help="folder of the archive of FEB and FBCYL (for --source feb and fbcyl; with ncaa it gives the sex of the FEB persons)")
    parser.add_argument("--catalogue", default=DEFAULT_CATALOGUE, help="the catalogue of competitions (sex of the FEB ones, category of the FBCYL ones)")
    parser.add_argument("--audit", help="write the audit of the run (changes against the previous links, what happened to the staff decisions, #1315) to this file")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    from src.market.link_audit import dump_audit
    from src.market.link_decisions import read_link_decisions

    args = _parser().parse_args(argv)
    root = Path(args.ext)
    try:
        decisions = [d for d in read_link_decisions(root) if d["source"] == args.source]
    except ValueError as error:
        print(f"decisions/links.json: {error}", file=sys.stderr)
        return 2
    try:
        document, report = _run(args, root, decisions)
    except NoData as missing:
        print(missing)
        return 1
    if args.audit:
        Path(args.audit).write_text(dump_audit(report), encoding="utf-8")
    _write(root, args.source, document)
    states, orphans = [link["status"] for link in document["links"]], report["decisions"]["orphans"]
    print(f"{args.source}: {states.count('linked')} linked, {states.count('review')} to review")
    if report["alerts"] or orphans:
        print(f"audit: {report['alerts']} links lost their state, {len(orphans)} orphan decisions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
