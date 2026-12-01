"""The possessions of a game played in two halves of 20 minutes (#1209): the NCAA men's games say their periods in ``HEADER.PERIODS`` and the events already have their clock from it
(``game_events``), but the tracker and what is built on its possessions measured every period as a quarter of ten minutes: the second half started at minute 10, its possessions came
out of their period, the last two minutes of the first half were taken at minute 8, and a game with an overtime counted 40 minutes.

Real NCAA men's games of ``tests/fixtures/ncaa``: one in regulation and one with an overtime (the third period).
"""
import pytest
from db_helpers import new_mock_db
from ncaa_helpers import fixture

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.live_core.clock import period_length, period_start
from src.database.aggregation.pipeline_period_stats import build_period_pipeline
from src.pbp.game_derived import DERIVED_VERSION, derive_game_fields
from src.pbp.game_possessions import analyse_game, game_minutes
from src.pbp.period_scheme import scheme_of
from src.pbp.possession_core import extract_possession_rows
from src.pbp.situation_stats import EDGE_WINDOW_S
from src.pbp.timeout_effects import TM_LAST_MINUTE_S

GAMES = {"game_mens_401829197": 40, "game_mens_ot_401812120": 45}       # minutes of each game


def _ncaa(name: str):
    return to_canonical(parse_summary(fixture(name)), {"competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "gender": "M", "conference": "X"}, {})


@pytest.fixture(scope="module", params=sorted(GAMES))
def game(request):
    return request.param, _ncaa(request.param)


def _bounds(doc, period):
    start = period_start(period, scheme_of(doc))
    return start, start + period_length(period, scheme_of(doc))


def test_every_possession_is_inside_its_half(game):
    _, doc = game
    assert (scheme_of(doc).periods, scheme_of(doc).minutes) == (2, 20)
    possessions = analyse_game(doc).possessions
    assert {p.period for p in possessions} >= {1, 2}
    for p in possessions:
        start, end = _bounds(doc, p.period)
        assert start <= p.start_elapsed <= p.end_elapsed <= end, (p.period, p.start_elapsed, p.end_elapsed)


def test_the_minutes_of_the_game_count_its_halves_and_its_overtime():
    docs = {name: _ncaa(name) for name in GAMES}
    assert {name: game_minutes(doc, False, max(p.period for p in analyse_game(doc).possessions)) for name, doc in docs.items()} == GAMES


def test_the_last_two_minutes_of_a_half_are_the_last_two_minutes_of_twenty(game):
    """``edges``: the possessions that start in the first and last two minutes of each period, with the length of the period of the game."""
    _, doc = game
    possessions = [p for p in analyse_game(doc).possessions if p.counted]
    derived = derive_game_fields(doc)
    for team in derived["TEAM"]:
        mine = [p for p in possessions if p.team_id == team["id"]]
        into = [(p.start_elapsed - _bounds(doc, p.period)[0], _bounds(doc, p.period)[1] - _bounds(doc, p.period)[0]) for p in mine]
        assert team["edges"]["start"]["poss"] == sum(1 for t, _ in into if t < EDGE_WINDOW_S)
        assert team["edges"]["end"]["poss"] == sum(1 for t, length in into if t >= length - EDGE_WINDOW_S)


ANALYSED_TIMEOUTS = {"game_mens_401829197": [(1, 301), (1, 523), (2, 1459), (2, 2254)], "game_mens_ot_401812120": [(1, 903), (2, 1443), (2, 2017)]}


def test_the_timeouts_of_both_halves_are_analysed_and_none_of_the_last_minute_of_a_half(game):
    """With quarters of ten minutes every timeout after minute 9 of the game fell in «the last minute» of its period and was left out: the second half had none."""
    name, doc = game
    entries = [e for team in derive_game_fields(doc)["TEAM"] for e in team["timeouts"] if e["caller"] == "own"]
    assert sorted((e["p"], e["t"]) for e in entries) == ANALYSED_TIMEOUTS[name]
    assert all(_bounds(doc, e["p"])[1] - e["t"] > TM_LAST_MINUTE_S for e in entries)


def test_the_clock_of_a_possession_row_is_what_remains_of_its_half(game):
    _, doc = game
    ids = [str(t["id"]) for t in doc["HEADER"]["TEAM"]]
    rows = extract_possession_rows(doc, False, str(doc["_id"]), {tid: {"name": tid} for tid in ids})
    second_half = [r for r in rows if r["Cuarto"] == "2"]
    assert second_half and second_half[0]["Tiempo_de_juego"] == "20:00"
    assert all(r["Tiempo_de_juego"] <= "20:00" for r in rows)


PERIODS = {"game_mens_401829197": [(1, 20, False), (2, 20, False)], "game_mens_ot_401812120": [(1, 20, False), (2, 20, False), (3, 5, True)]}


def test_the_periods_of_the_derived_are_two_halves_of_twenty_and_the_overtime_is_marked():
    """``DERIVED.TEAM[].periods``: the minutes of each period (the pace of the period divides by them) and ``ot`` on an overtime, which is the third period of a game in halves (#1101)."""
    for name, expected in PERIODS.items():
        for team in derive_game_fields(_ncaa(name))["TEAM"]:
            assert [(p["p"], p["minutes"], p.get("ot", False)) for p in team["periods"]] == expected


def test_the_season_figures_by_period_put_the_overtime_of_a_game_in_halves_in_its_own_bucket():
    """The pipeline of the reports (``build_period_pipeline``) groups the periods as the web does: the halves and the overtime, never a «third quarter»."""
    collection = new_mock_db()["ncaa_periods"]
    for name in PERIODS:
        doc = _ncaa(name)
        collection.insert_one({**doc, "DERIVED": derive_game_fields(doc)})
    buckets = {raw["_id"]["bucket"] for raw in collection.aggregate(build_period_pipeline(DERIVED_VERSION))}
    assert buckets == {"1", "2", "OT"}
