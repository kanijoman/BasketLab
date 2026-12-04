"""Entry point of the cleaning of the store of images (#1275): ``python run_media_gc.py --media web-media [--today 2026-12-11] [--grace-days 7]``.

Deletes from ``m/`` of the store (the clone of the ``web-media`` branch) the images that no index names and have been unreferenced for the grace period, and keeps the count in ``index/gc.json``
(``src/local_data/media_gc``). Prints ``kept=… candidates=… deleted=… freed_bytes=…``. Exit code 2 when it is not safe to clean (no index, or one that cannot be read): nothing is deleted.
"""
import argparse
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Clean the store of images shared by Analytics and Talent")
    parser.add_argument("--media", required=True, help="the clone of the web-media branch")
    parser.add_argument("--today", help="the day (YYYY-MM-DD; today by default)")
    parser.add_argument("--grace-days", type=int, default=None, help="days an image must go unreferenced before it is deleted")
    args = parser.parse_args(argv)

    from src.local_data.media_gc import GRACE_DAYS, MediaGcError, collect

    try:
        report = collect(args.media, date.fromisoformat(args.today) if args.today else date.today(), args.grace_days if args.grace_days is not None else GRACE_DAYS)
    except MediaGcError as error:
        print(error, file=sys.stderr)
        return 2
    print(" ".join(f"{key}={value}" for key, value in report.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
