"""Regenerate ``web_data_fiba/``: a REAL publication of ``publish_external`` with ONE competition of FIBA that has a calendar of groups (#1270; #1233).

The EuroLeague Women 2026/27 as the page of its event was on 04/12/2026 (``tests/fixtures/fiba/euroleague-women-26-27``: the first group phase played, the second one to play with its kick-offs not
fixed): its listing is kept as the refresh keeps it (``FibaSource.schedule``, ``archive-ext/fiba/schedule.json``) and ``publish_external`` makes the calendar from it, groups E and F of six teams. The rows
are the real FEB games badged as FIBA, as in ``web_data_ext``: the web reads the calendar for the teams and the results of the groups. The secret is the one of ``web_data``: these are fixtures.
Sealing is random, so the directory is committed and only regenerated on demand (``python tests/local_vectors/generate_web_data_fiba.py``); ``test_local_web_fiba_vectors.py`` checks that it still
says what the exporter says today. ``frontend/e2e/fiba-grupos.spec.ts`` serves it as the ``web-data-ext`` branch.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(HERE), str(HERE.parent)]

import mongomock  # noqa: E402
from fiba_helpers import flight  # noqa: E402
from generate_web_data_ext import DAY, SECRET  # noqa: E402
from market_helpers import FixtureSource  # noqa: E402
from mongomock_handler import mongomock_handler  # noqa: E402

from src.external import registry  # noqa: E402
from src.external.fiba_page import parse_event_games  # noqa: E402
from src.external.fiba_source import _NOT_KEPT  # noqa: E402
from src.external.publish import publish_external  # noqa: E402
from src.external.refresh import refresh_source  # noqa: E402
from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.services.competition_catalogue import load_catalogue  # noqa: E402

OUT = HERE / "web_data_fiba"
EVENT = "euroleague-women-26-27"
COLLECTION = "FIBA_EuroLeague_Women_2026_"
ENTRIES = [{"competition": "EuroLeague Women", "season_label": "2026/2027", "season_value": "2026", "league": "fiba", "division": "Senior", "gender": "F", "fiba": {"event": EVENT}}]


def build(out_dir: Path) -> dict:
    """The publication in ``out_dir`` (returns its manifest)."""
    saved = dict(registry.SOURCES)
    registry.SOURCES.clear()
    work = Path(tempfile.mkdtemp(prefix="web-data-fiba-"))
    try:
        catalogue_path = work / "competitions.json"
        catalogue_path.write_text(json.dumps({"competitions": ENTRIES}), encoding="utf-8")
        catalogue = load_catalogue(catalogue_path)
        registry.register(FixtureSource("fiba"))
        archive = work / "archive-ext"
        refresh_source("fiba", catalogue, mongomock.MongoClient()["BASKETBALL"], archive, DAY)
        listing = [{k: v for k, v in g.items() if k not in _NOT_KEPT} for g in parse_event_games(flight(EVENT))]          # what ``FibaSource.schedule`` keeps
        (archive / "fiba" / "schedule.json").write_text(json.dumps({"events": {EVENT: listing}}, sort_keys=True), encoding="utf-8")
        return publish_external(archive, out_dir, catalogue, mongomock_handler(), ScopedSealer(SECRET, open_access=True))
    finally:
        registry.SOURCES.clear()
        registry.SOURCES.update(saved)
        shutil.rmtree(work, ignore_errors=True)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    manifest = build(OUT)
    print("wrote", OUT, sum(1 for p in OUT.rglob("*") if p.is_file()), "files,", len(manifest["calendar"]), "calendar")


if __name__ == "__main__":
    main()
