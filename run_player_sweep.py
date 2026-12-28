"""Entry point of the sweep of the players' pages (#1412): ``python run_player_sweep.py --ext DIR [--budget N]``.

Asks FEB for the page of who has played and is on no roster (full name, birth date, nationality) and leaves what it says in ``DIR/players/`` (``src/market/player_sweep``). ``DIR`` is the private
``basketlab-archive-ext`` and its ``rosters/`` say who is on one, so it goes after ``run_roster_sweep.py``. Each player is asked for once, the newest season first and at most ``--budget`` of them per run: the first load
is about 4,000 (almost two hours) and the next run goes on where this one stopped. The games come from the archive restored into an ephemeral Mongo (``MONGODB_CONNECTION_STRING``), only their ids are read.
The log of the workflow is public: it has counts, never an id. Exit code 1 when FEB stopped answering (it is down, or its pages changed: a red run is how that gets noticed), 2 without a connection.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

DEFAULT_BUDGET = 1500        # players per run: about 40 minutes at one page per second and a half


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Read the FEB pages of the players on no roster into the folder players/ of basketlab-archive-ext")
    parser.add_argument("--ext", required=True, help="the external archive (it has rosters/, and players/ goes there)")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="players to ask for in this run")
    args = parser.parse_args(argv)

    from src.database.shared_handler import shared_handler
    from src.market.player_sweep import squads_of_players, sweep_players
    from src.market.roster_store import PLAYERS, ROSTERS, read_rosters
    from src.services.competition_catalogue import DEFAULT_CATALOGUE, load_catalogue
    from src.services.derived_backfill import feb_collection_names

    handler = shared_handler()
    if not handler.is_connected():
        print("No se pudo conectar a la base de datos", file=sys.stderr)
        return 2
    names = sorted(feb_collection_names(handler.connection.client["BASKETBALL"]))
    squads = squads_of_players(handler.connection, names, load_catalogue(DEFAULT_CATALOGUE))
    started = time.time()
    print(f"{len(squads)} players in the games", flush=True)
    summary = sweep_players(os.path.join(args.ext, PLAYERS), squads, read_rosters(os.path.join(args.ext, ROSTERS)), budget=args.budget)
    print(f"asked for {summary['planned']} players on no roster: {summary['read']} read, {summary['gone']} retired by FEB, {summary['blank']} blank, {len(summary['missing'])} did not answer (asked again next run), "
          f"{summary['left']} left for the next run, files changed: {', '.join(summary['changed']) or 'none'} ({time.time() - started:.0f} s)")
    return 1 if summary["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
