"""Entry point of the NCAA roster sweep (#1293): ``python run_ncaa_roster_sweep.py --out DIR [--budget N]``.

Asks ESPN for the roster of every Division I team of the seasons of the NCAA entries of the catalogue (the year of college, the birth country and the height of each player: what the link with FEB
needs and the games do not say) and merges it into ``DIR`` (``ncaa-rosters/`` of the private ``basketlab-archive-ext``; ``src/external/ncaa_roster_sweep``). The current season whole every day, the closed
ones once, at most ``--budget`` teams of them per run. Exit code 1 when teams were asked for and none answered (ESPN down or the answer changed: a red run is how that gets noticed).
"""
import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

DEFAULT_BUDGET = 1200        # teams of the closed seasons per run: about 20 minutes at one request a second (the current season, some 740 teams, is always swept whole)


def ncaa_seasons(catalogue: Iterable[Dict[str, Any]]) -> List[int]:
    """The years the seasons of the NCAA entries start in, paused ones too (an older season is still read), once each."""
    return sorted({int(e["season_value"]) for e in catalogue if e.get("league") == "ncaa"})


def main(argv: Optional[List[str]] = None, client: Any = None, catalogue: Optional[List[Dict[str, Any]]] = None) -> int:
    from src.external.ncaa_client import NcaaClient
    from src.external.ncaa_roster_sweep import sweep_ncaa_rosters
    from src.services.competition_catalogue import DEFAULT_CATALOGUE

    parser = argparse.ArgumentParser(description="Sweep the NCAA rosters into the folder ncaa-rosters/ of basketlab-archive-ext")
    parser.add_argument("--out", required=True, help="the ncaa-rosters/ folder")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="teams of the closed seasons per run (the current season is always swept whole)")
    args = parser.parse_args(argv)
    entries = catalogue if catalogue is not None else json.loads(Path(DEFAULT_CATALOGUE).read_text(encoding="utf-8"))["competitions"]
    started = time.time()
    summary = sweep_ncaa_rosters(client or NcaaClient(), args.out, ncaa_seasons(entries), budget=args.budget)
    print(f"asked {summary['planned']} teams, swept {summary['swept']}, {len(summary['missing'])} did not answer, {summary['left']} closed-season teams left for the next run, "
          f"files changed: {', '.join(summary['changed']) or 'none'}{'' if summary['complete'] else ' (incomplete)'} ({time.time() - started:.0f} s)")
    return 1 if summary["planned"] and not summary["swept"] else 0


if __name__ == "__main__":
    sys.exit(main())
