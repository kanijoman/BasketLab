"""The external converters write the starters of their source as FEB does (#1222): ``inn`` = ``1`` for the five of the tip-off and ``0`` for the rest. They wrote only ``sta``
(``*``, the convention the minutes reconciliation reads), and the replay of the engine (``game_onoff``: IN/OUT, lineups and rotations) reads the starters from ``inn``: without
it they came from the rule of the moves (who first appears other than by entering), which gets them right in the real NCAA game but is not guaranteed.

Real games of ``tests/fixtures``: NCAA (ESPN), EuroLeague, FIBA and ACB.
"""
import gzip
import json
from pathlib import Path

import pytest
from euroleague_helpers import read_game
from ncaa_helpers import fixture

from src.external.acb_canonical import to_canonical as acb_canonical
from src.external.acb_page import parse_game as parse_acb
from src.external.euroleague_canonical import to_canonical as euroleague_canonical
from src.external.fiba_canonical import to_canonical as fiba_canonical
from src.external.fiba_page import parse_game as parse_fiba
from src.external.ncaa_canonical import to_canonical as ncaa_canonical
from src.external.ncaa_page import parse_summary
from src.pbp.game_events import game_events
from src.pbp.onoff_stats import tip_off_starters

FIXTURES = Path(__file__).parent / "fixtures"


def _ncaa():
    return ncaa_canonical(parse_summary(fixture("game_mens_401829197")), {"competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "gender": "M", "conference": "WCC"}, {})


def _euroleague():
    return euroleague_canonical(read_game("E2025_1", "games_E2025", 1), {"competition": "EuroLeague", "season_value": "2025", "season_label": "2025/2026", "league": "euroleague",
                                                                         "gender": "M", "euroleague": {"competition": "E"}})


def _fiba():
    return fiba_canonical(parse_fiba(gzip.decompress((FIXTURES / "fiba" / "123004.flight.gz").read_bytes()).decode("utf-8")))


def _acb():
    flight = lambda name: gzip.decompress((FIXTURES / "acb" / f"{name}.flight.gz").read_bytes()).decode("utf-8")      # noqa: E731
    match = next(m for m in json.loads((FIXTURES / "acb" / "team-matches.json").read_text(encoding="utf-8"))["matches"] if m["id"] == 105383)
    return acb_canonical(parse_acb(flight("105383.estadisticas"), flight("105383.jugadas")), match,
                         {"competition": "Liga Endesa", "season_value": "2026", "season_label": "2026/2027", "league": "acb", "gender": "M", "acb": {"competition_id": 1, "edition_id": 91}})


SOURCES = {"ncaa": _ncaa, "euroleague": _euroleague, "fiba": _fiba, "acb": _acb}


@pytest.fixture(scope="module", params=sorted(SOURCES))
def doc(request):
    return SOURCES[request.param]()


def test_every_team_has_the_five_starters_of_its_source_in_inn(doc):
    for team in doc["BOXSCORE"]["TEAM"]:
        flagged = {p["id"] for p in team["PLAYER"] if p.get("inn") == "1"}
        assert len(flagged) == 5 and flagged == {p["id"] for p in team["PLAYER"] if p.get("sta") == "*"}
        assert all(p.get("inn") in ("0", "1") for p in team["PLAYER"])


def test_the_replay_takes_the_starters_of_the_box(doc):
    starters = tip_off_starters(doc, game_events(doc, False), is_fbcyl=False)
    assert set(starters) == {p["id"] for team in doc["BOXSCORE"]["TEAM"] for p in team["PLAYER"] if p.get("sta") == "*"}


def test_a_partial_set_of_flagged_starters_falls_back_to_the_moves_regression():
    """A source that flags only some of the five (here, the real NCAA game with one starter unflagged) must not cut the five of the tip-off:
    the replay takes the box only with exactly five flagged and otherwise who the moves say, as it did before the converters wrote ``inn``
    (review of #1226)."""
    doc = _ncaa()
    real = {p["id"] for team in doc["BOXSCORE"]["TEAM"] for p in team["PLAYER"] if p.get("sta") == "*"}
    next(p for p in doc["BOXSCORE"]["TEAM"][0]["PLAYER"] if p.get("inn") == "1")["inn"] = "0"
    assert set(tip_off_starters(doc, game_events(doc, False), is_fbcyl=False)) == real
