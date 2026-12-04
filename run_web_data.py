"""Entry point of the web artifacts (#328): ``python run_web_data.py --out DIR [--collection NAME ...] [--closed] [--workers N]``.

Writes what the web reads (``src/local_data/web_data``): the sealed rows, reports and calendars of every games collection and the manifest ``index.json``. Needs
``PACKAGE_MASTER_KEY`` (or ``PACKAGE_PASSWORD``, >= 8 characters) like the live packages. The workflow ``web-data.yml`` starts from the previous
publication so that what did not change keeps its bytes, and a competition whose games and code are the same as in it is not computed again (#700, ``build_cache``). ``--closed`` leaves the open scope out (the beta is over).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def _other_sources(ext):
    """The bio of every source of each FEB person (``market.person_bio``, #1101), or none without the external archive."""
    from pathlib import Path

    if not ext or not Path(ext).is_dir():
        return None
    from src.market.person_bio import person_candidates

    return person_candidates(ext)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Publish the sealed rows and reports for the web")
    parser.add_argument("--out", required=True)
    parser.add_argument("--collection", action="append", help="only this collection (repeatable); the rest of the previous publication is kept")
    parser.add_argument("--closed", action="store_true", help="do not wrap for the open scope")
    parser.add_argument("--scouting", action="append", help="also scout the teams of this collection (repeatable); default: the competitions where a club of interest plays")
    parser.add_argument("--no-images", action="store_true", help="do not publish the crest and the photos of the teams of the newest season (the DOCX of the individual scouting, #717)")
    parser.add_argument("--no-calendar", action="store_true", help="do not publish the calendar of the competitions of the newest season (#842: it is read from the federations on every run, about a minute)")
    parser.add_argument("--no-scouting", action="store_true", help="do not publish the full scouting of the rival (it takes about ten seconds per team)")
    parser.add_argument("--ext", help="the external archive (rosters/, fiba/, acb/): the individual scouting takes the highest height of every source (#1101); a missing folder is no bio of other sources")
    parser.add_argument("--archive-freshness", action="store_true", help="put when the refresh of the archive last tried and last worked (FEB and FBCYL) in the manifest, read from the runs of archive-refresh.yml with GITHUB_TOKEN (#1147)")
    parser.add_argument("--media", help="the store of images shared with Talent (#1273: a clone of the web-media branch): the crests and photos go there and the scouting references them")
    parser.add_argument("--workers", type=int, default=1, help="compute the sections whose code changed in this many processes, each with its own connection (#945; default 1: in series)")
    args = parser.parse_args(argv)

    from src.database.shared_handler import shared_handler
    from src.live_prep.package_sealing import make_sealer
    from src.local_data import archive_freshness, parallel_sections
    from src.local_data.build_stats import BuildStats
    from src.local_data.calendar_export import CalendarSource
    from src.local_data.images_export import RECENT_SEASONS, Source, recent_season_collections
    from src.local_data.seeds_export import season_seeds
    from src.local_data.web_data import publish_web_data
    from src.local_data.scouting_export import fbcyl_interest_clubs, interest_clubs, scouting_collections
    from src.local_data.competition_gender import competition_genders
    from src.services.competition_category import competition_categories
    from src.services.competition_catalogue import DEFAULT_CATALOGUE, fbcyl_groups, load_catalogue
    from src.services.derived_backfill import fbcyl_collection_names, feb_collection_names

    handler = shared_handler()
    db = handler.connection.client["BASKETBALL"]
    # #991: the web publishes the current season and the previous one; older seasons stay in the private archive and in talent-data. An explicit --collection is published as asked.
    names = args.collection or sorted(recent_season_collections(set(feb_collection_names(db)) | set(fbcyl_collection_names(db)), RECENT_SEASONS))
    try:
        sealer = make_sealer({"mode": "scoped", "open": not args.closed}, os.environ)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    scouting = [] if args.no_scouting else (args.scouting or [n for n in scouting_collections(handler, interest_clubs(), fbcyl_interest_clubs()) if n in names])
    catalogue = load_catalogue(DEFAULT_CATALOGUE)
    started = time.time()
    stats = BuildStats("web-data")

    def on_section(name, section, seconds, reused):
        # what each section cost, and which ones were reused because nothing changed (#700): the log is how a slow build is told apart from a stuck one; the stats (#1139) keep it
        stats(name, section, seconds, reused)
        print(f"  {name} · {section}: {'reused' if reused else f'{seconds:.1f} s'}", flush=True)

    from src.local_data.media_store import MediaStore

    images = None if args.no_images else Source(bio=_other_sources(args.ext))
    media = MediaStore(args.media, sealer.master, "web-data") if args.media and images is not None else None
    if images is not None:
        images.media = media
    manifest = publish_web_data(handler, args.out, sealer, names, keep_others=bool(args.collection), scouting=scouting,
                                on_collection=lambda name: print(f"{name}: {time.time() - started:.0f} s"), on_section=on_section,
                                image_source=images,
                                calendar_source=None if args.no_calendar else CalendarSource(), fbcyl_groups=fbcyl_groups(catalogue), genders=competition_genders(handler, names, catalogue),
                                categories=competition_categories(names, catalogue), given={"seeds": season_seeds(handler, names)},
                                sources=archive_freshness.archive_freshness() if args.archive_freshness else None,
                                sections_runner=parallel_sections.in_processes(args.workers) if args.workers > 1 else None)
    if media is not None:
        media.save_index()
    stats.finish(args.out)
    size = sum(e["bytes"] for e in manifest["rows"] + manifest["reports"])
    print(f"{len(manifest['rows'])} competitions, {size / 1024:.0f} KB (manifests), {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
