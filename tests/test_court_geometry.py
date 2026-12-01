"""The court of each source (#1223): the shots are classified with the lines of the rules their game was played with. The NCAA's lane is 3.66 m wide (12 ft), not FIBA's 4.90 m: a
shot between both lines, inside the depth of the lane, is a short two («Tiro corto») in the NCAA and «Zona» with FIBA's. The three-point line (6.75 m, 6.60 m in the corners) is the
same; the restricted area and the band of the centre three are common to every source (the centre three is a sector of the analysis, decision of 01/12/2026).

Real games of ``tests/fixtures/ncaa`` (men and women): ESPN gives the shots in whole feet, so the shots of the band are the ones at 7 and 8 feet of the axis.
"""
import json
from collections import Counter
from pathlib import Path

import pytest
from db_helpers import new_mock_db
from ncaa_helpers import fixture

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.live_core.engine import LiveEngine
from src.live_core.zones import COURTS, CX, FIBA, NCAA, classify_shot, court_of, feb_to_fiba
from src.pbp.game_derived import derive_game_fields
from src.services.assist_links import extract_links
from src.shotcharts.feb_zones import stream_zone_counts_feb
from src.shotcharts.owned_shots import iter_owned_shots

BAND_GAMES = {"game_mens_nameless_dnp_401829462": "M", "game_womens_401825641": "F"}       # each with two shots between the NCAA's lane line and FIBA's


def _ncaa(name: str, gender: str):
    return to_canonical(parse_summary(fixture(name)), {"competition": "D1", "season_value": "2025", "season_label": "2025/2026", "gender": gender, "conference": "X"}, {})


@pytest.fixture(scope="module", params=sorted(BAND_GAMES))
def game(request):
    return _ncaa(request.param, BAND_GAMES[request.param])


def _shots(doc):
    return doc["SHOTCHART"]["SHOTS"]


def _lateral(shot):
    x, y = feb_to_fiba(float(shot["x"]), float(shot["y"]), int(shot["team"]))
    return abs(x - CX), y


def _band(doc):
    return [s for s in _shots(doc) if NCAA.key_half_width < _lateral(s)[0] <= FIBA.key_half_width and _lateral(s)[1] <= 5.8]


def _zones(doc, team=None, made=None):
    return Counter(classify_shot(s, court_of(doc))["zone"] for s in _shots(doc)
                   if (team is None or int(s["team"]) == team) and (made is None or (str(s["m"]) == "1") == made))


@pytest.mark.parametrize("league, court", [("ncaa", NCAA), ("FEB", FIBA), ("FBCYL", FIBA), ("acb", FIBA), ("fiba", FIBA), ("euroleague", FIBA), (None, FIBA)])
def test_the_court_of_a_game_is_the_one_of_its_source(league, court):
    assert court_of({"_league": league}) is court


def test_a_shot_between_the_ncaa_lane_line_and_the_fiba_one_is_a_short_two_in_the_ncaa(game):
    band = _band(game)
    assert len(band) == 2
    assert [classify_shot(s, court_of(game))["zone"] for s in band] == ["short_mid_range"] * 2
    assert [classify_shot(s)["zone"] for s in band] == ["key_area"] * 2           # with FIBA's lines (FEB, FBCYL, ACB, EuroLeague, FIBA) they are in the lane


def test_a_shot_on_the_ncaa_lane_line_is_in_the_lane():
    """6 feet of the axis (1.8288 m) is the line of the NCAA's lane, and the line belongs to the lane: the conversion of ESPN's feet leaves it 1.5 mm inside."""
    games = {"game_mens_ot_401812120": "M", "game_womens_ot_401827769": "F"}
    on_line = [s for name, gender in games.items() for s in _shots(_ncaa(name, gender)) if abs(_lateral(s)[0] - 6 * 0.3048) < 0.01 and _lateral(s)[1] <= 5.8]
    assert len(on_line) == 6
    assert {classify_shot(s, NCAA)["zone"] for s in on_line} <= {"restricted_area", "key_area"}


def test_the_engine_counts_the_zones_of_a_game_with_the_court_of_its_source(game):
    zones = LiveEngine().update(game)["zones"]
    team_ids = [str(t["id"]) for t in game["HEADER"]["TEAM"]]
    for slot, tid in enumerate(team_ids):
        assert Counter({zone: cell["a"] for zone, cell in zones[tid].items() if cell["a"]}) == _zones(game, team=slot)


def test_the_published_shots_and_the_zone_counts_use_the_court_of_the_source(game):
    collection = new_mock_db()["ncaa_games"]
    collection.insert_one(dict(game))
    published = [slot for slot, team in enumerate(game["HEADER"]["TEAM"]) if team.get("division1") is not False]      # #1061: a team that is not Division I is not published
    assert Counter(row[5] for row in iter_owned_shots(collection, False)) == sum((_zones(game, team=slot) for slot in published), Counter())
    counts = stream_zone_counts_feb(collection, None, None)
    assert Counter({zone: cell["fga"] for zone, cell in counts.items() if cell["fga"]}) == _zones(game)


def test_the_assisted_baskets_carry_the_zone_of_the_court_of_the_source(game):
    baskets = extract_links(game, False).baskets
    assert Counter(b["zone"] for b in baskets if b["zone"]) == _zones(game, made=True)


def test_the_points_in_the_paint_use_the_lane_of_the_source(game):
    derived = derive_game_fields(game)
    for slot, team in enumerate(derived["TEAM"]):
        paint = _zones(game, team=slot, made=True)
        assert team["pts_paint"] == 2 * (paint["restricted_area"] + paint["key_area"])


def test_the_web_draws_the_courts_the_shots_are_classified_with():
    """``frontend/src/lib/courts.json`` (what ``FibaCourtSVG`` draws) has the lines of ``COURTS``, and nothing else."""
    web = json.loads((Path(__file__).resolve().parents[1] / "frontend/src/lib/courts.json").read_text(encoding="utf-8"))
    assert web == {name: {"keyHalfWidth": pytest.approx(c.key_half_width), "threeRadius": pytest.approx(c.three_r), "cornerX": pytest.approx(c.corner_x)} for name, c in COURTS.items()}
