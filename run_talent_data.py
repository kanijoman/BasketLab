"""Entry point of the Talent publication (#878): ``python run_talent_data.py --out DIR [--rosters DIR] [--ext DIR] [--collection NAME ...] [--closed]``.

Writes what BasketLab Talent reads (``src/market/publish``): one sealed file per competition and season with a row per player, team and competition, and the manifest ``index.json``. Needs
``TALENT_MASTER_KEY`` (>= 32 characters), the master key of Talent alone (#1375, ``src/market/access``), and with ``--media`` also ``PACKAGE_MASTER_KEY`` (or ``PACKAGE_PASSWORD``), the one of the store
of images it shares with Analytics. ``--rosters`` is the ``rosters/`` folder of the private ``basketlab-archive-ext`` (the roster sweep writes it, #905): without it the rows have no birth date, height
or position. The workflow ``talent-data.yml`` starts from the previous publication so that what did not change keeps its bytes.
"""
import argparse
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def read_external_bio(root):
    """The bio the linked external players lend to FEB persons (#979): ``links/<source>.json`` and ``<source>/`` of the external archive at ``root``, for FIBA and for ACB (#886)."""
    from src.market.external_bio import read_external_bios as read

    return read(root)


def read_links(root):
    """``{id: FEB person id}`` of the ``linked`` links of every source whose rows are published, from ``links/<source>.json`` of the archive at ``root``: FBCYL (#996), FIBA and NCAA (#1330), and the persons of FEB
    with several ids (#1407)."""
    from src.market.external_rows import read_row_links

    return read_row_links(root)


def read_review(root):
    """The links of every source (``links/<source>.json`` of the external archive at ``root``) with the decisions of the staff on them, for the review queue (#980) and the links of each profile (#1413): nothing is linked
    from them."""
    from src.market.review_queue import read_review_links

    return read_review_links(root)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Publish the sealed player rows of BasketLab Talent")
    parser.add_argument("--out", required=True)
    parser.add_argument("--rosters", help="folder with rosters/<season>.json (default: no rosters)")
    parser.add_argument("--ext", help="the external archive (basketlab-archive-ext) with links/fiba.json and fiba/ (the linked players lend their bio, #979) and links/fbcyl.json (the FBCYL players linked to a FEB person, #996), links/feb.json (the FEB persons with several ids, #1407) and decisions/clubs.json (the clubs with access, #1375)")
    parser.add_argument("--collection", action="append", help="only this collection (repeatable); only for tests: the competitions of the others are not published")
    parser.add_argument("--archive-freshness", action="store_true", help="put when the refresh of the archive last tried and last worked in the manifest, read from the runs of archive-refresh.yml with GITHUB_TOKEN (#1251)")
    parser.add_argument("--closed", action="store_true", help="do not wrap for the open scope")
    parser.add_argument("--media", help="the store of images shared with Analytics (#1273: a clone of the web-media branch): the photo of the persons whose most recent source is an external one is kept there and published (#1274)")
    parser.add_argument("--coverage", help="write the coverage report of the bio (position, height, birth, nationality per competition and the persons with most minutes that miss a field, #1314) to this file; it is not published; it runs with the publication, so it needs the same Mongo and keys")
    args = parser.parse_args(argv)

    from src.database.shared_handler import shared_handler
    from src.live_prep.package_sealing import ScopedSealer, make_sealer
    from src.local_data import archive_freshness
    from src.local_data.build_stats import BuildStats
    from src.market.access import master_of, read_clubs
    from src.market.publish import publish_talent_data
    from src.market.roster_store import read_rosters
    from src.services.competition_catalogue import DEFAULT_CATALOGUE, load_catalogue
    from src.services.derived_backfill import fbcyl_collection_names, feb_collection_names

    handler = shared_handler()
    db = handler.connection.client["BASKETBALL"]
    names = args.collection or sorted(set(feb_collection_names(db)) | set(fbcyl_collection_names(db)))
    if args.ext and not args.collection:
        from src.market.external_rows import restore_external

        names = sorted(set(names) | set(restore_external(args.ext, db)))          # #1330: the reliable games of FIBA and NCAA are competitions of Talent
    try:
        sealer = ScopedSealer(master_of(os.environ), open_access=not args.closed)
        media_master = make_sealer({"mode": "scoped"}, os.environ).master if args.media else ""          # the store is shared with Analytics: the key of the packages, not the one of Talent
        clubs = read_clubs(args.ext)
        roster = read_rosters(args.rosters) if args.rosters else []
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    external = read_external_bio(args.ext) if args.ext else {}
    links = read_links(args.ext) if args.ext else {}
    review = read_review(args.ext) if args.ext else {}
    from src.market.bio_decisions import read_bio_decisions

    try:
        decisions = read_bio_decisions(args.ext)
    except ValueError as error:
        print(f"decisions/bio.json: {error}", file=sys.stderr)
        return 2
    from src.local_data.images_source import Source
    from src.local_data.media_store import MediaStore

    images = None
    if args.media:
        images = Source()
        images.media = MediaStore(args.media, media_master, "talent-data")
    started = time.time()
    covered: dict = {}
    rows_sink = covered.update if args.coverage else None
    photo_result: dict = {}
    photo_sink = (lambda expected, photos, missing: photo_result.update(expected=expected, published=photos, missing=missing)) if args.coverage else None
    unknown = []
    stats = BuildStats("talent-data")
    manifest = publish_talent_data(handler.connection, args.out, sealer, names, load_catalogue(DEFAULT_CATALOGUE), roster_rows=roster, external_bio=external, links=links, decisions=decisions, review_links=review,
                                   on_competition=lambda c, players, groups: print(f"{c.key}: {players} players, {groups} collections, {time.time() - started:.0f} s", flush=True),
                                   on_unknown=unknown.extend, on_section=stats, on_rows=rows_sink, on_photos=photo_sink,
                                   sources=archive_freshness.archive_freshness() if args.archive_freshness else None, images=images, clubs=clubs)
    if images is not None:
        images.media.save_index()
    stats.finish(args.out)
    if unknown:
        print(f"{len(unknown)} collections say neither their competition nor their season and are left out: {', '.join(unknown)}")
    size = sum(e["bytes"] for e in manifest["competitions"])
    if args.coverage:
        from src.market.bio_coverage import coverage_report, dump_report

        Path(args.coverage).write_text(dump_report(coverage_report(covered, photos=photo_result or None)), encoding="utf-8")
    print(f"{len(manifest['competitions'])} competitions, {size / 1024:.0f} KB, {sum(e['players'] for e in manifest['competitions'])} rows, {len(roster)} roster rows, {len(external)} persons with external bio, {len(links)} identity links, {sum(len(f) for f in decisions.values())} staff bio decisions, {len(manifest['grants']) - 1} clubs with access, {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
