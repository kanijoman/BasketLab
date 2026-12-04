"""Regenerate ``calendar_fiba.json`` (#1233): the calendar of the EuroLeague Women 2026/27 that ``fiba_calendar.event_calendar`` makes from the REAL page of its event captured on 04/12/2026
(``tests/fixtures/fiba/euroleague-women-26-27``), the second group phase to play. The web tests read it (``frontend/src/test/forecastFixtures.ts``); ``test_external_fiba_calendar.py`` checks that it is
still what the code makes. ``python tests/local_vectors/generate_fiba_calendar.py``.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(HERE.parent)]

from fiba_helpers import flight  # noqa: E402

from src.external.fiba_calendar import event_calendar  # noqa: E402
from src.external.fiba_page import parse_event_games  # noqa: E402

OUT = HERE / "calendar_fiba.json"
EVENT = "euroleague-women-26-27"
COLLECTION = "FIBA_EuroLeague_Women_2026_"


def build() -> dict:
    return event_calendar({"events": {EVENT: parse_event_games(flight(EVENT))}}, {"fiba": {"event": EVENT}}, COLLECTION, {})


def main() -> None:
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
