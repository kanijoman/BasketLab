"""The pace of a game, in one place (#1174): the possessions of the game (the exact ones of the tracker that ``DERIVED`` stores, or the box estimate when the game is not reliable;
the mean of both teams) per 40 minutes PLAYED, overtime included, in every competition (decided 30/11/2026).

``pbp.game_possessions.game_pace`` is that definition in Python (the package of the live app reads it); the web reads it from the rows the season pipelines publish
(``gameLog.gamePace``: FEB rows per 40 minutes, FBCYL rows with the real count and ``game_minutes``). Both must give the same number for the same game.
"""
import copy
import gzip
import json
import sys
from pathlib import Path

import pytest
from db_helpers import new_mock_db

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

from fbcyl_games import build_games  # noqa: E402
from src.database.aggregation import AggregationPipelineBuilder  # noqa: E402
from src.database.aggregation.fbcyl_per_game_pipeline import build_fbcyl_season_rows_pipeline  # noqa: E402
from src.pbp.game_derived import derive_game_fields  # noqa: E402
from src.pbp.game_possessions import game_pace  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def _row_pace(row):
    """``gameLog.gamePace`` of the web for a published row: FBCYL rows (they carry fouls) are scaled by their minutes; FEB rows are already per 40."""
    scale = 40 / row["game_minutes"] if "fouls" in row else 1
    return (row["possessions"] + row["opponent_possessions"]) / 2 * scale


def _feb_rows(game):
    col = new_mock_db("game_pace")["LF_CHALLENGE_2026_2027_Liga_Regular_Único"]
    col.insert_one(game)
    return list(col.aggregate(AggregationPipelineBuilder.build_season_rows_pipeline()))


def _real_feb(overtime=False):
    game = json.loads(gzip.decompress((FIXTURES / "onoff" / "feb_2536901.json.gz").read_bytes()))
    game["DERIVED"] = derive_game_fields(game)                      # as the archive stores it
    return game


@pytest.mark.parametrize("stored", [True, False], ids=["with DERIVED", "without DERIVED"])
def test_the_pace_of_a_feb_game_is_the_one_the_web_reads_from_its_rows(stored):
    """With ``DERIVED`` both read its possessions; a game stored without it yet (before ``run_backfill_derived``) is the box estimate for the pipelines, and so for
    ``game_pace`` (review of #1221: the tracker's count of a reliable game is not what the rows say)."""
    game = _real_feb() if stored else json.loads(gzip.decompress((FIXTURES / "onoff" / "feb_2536901.json.gz").read_bytes()))
    rows = _feb_rows(copy.deepcopy(game))
    assert len(rows) == 2
    for row in rows:
        assert _row_pace(row) == pytest.approx(game_pace(game), abs=0.01)


def test_the_pace_is_per_40_minutes_played_with_the_overtime():
    """The same possessions in a game with an overtime (45 minutes played) are a lower pace: 40/45 of it."""
    game = _real_feb()
    regulation = game_pace(game)
    game["HEADER"]["QUARTERS"]["QUARTER"] = game["HEADER"]["QUARTERS"]["QUARTER"] + [dict(game["HEADER"]["QUARTERS"]["QUARTER"][-1])]
    assert game_pace(game, minutes=45) == pytest.approx(regulation * 40 / 45)


def _fbcyl_rows(period, durations=(10, 10, 10, 10)):
    games = copy.deepcopy(build_games())
    for game in games:
        game["stats"]["periodDurationList"], game["stats"]["period"] = list(durations), period
    col = new_mock_db("fbcyl_pace")["FBCYL_LEAGUE"]
    col.insert_many(games)
    return list(col.aggregate(build_fbcyl_season_rows_pipeline()))


@pytest.mark.parametrize("period, durations, minutes", [(4, (10, 10, 10, 10), 40), (5, (10, 10, 10, 10), 45), (6, (10, 10, 10, 10), 50), (5, (8, 8, 8, 8), 37), (None, (10, 10, 10, 10), 40)])
def test_an_fbcyl_row_counts_the_minutes_of_its_overtimes(period, durations, minutes):
    """``stats.period`` is the last period played: each one past the fourth is an overtime of 5 minutes, as in FEB (#1174: the pace was per 40 minutes of the regulation only)."""
    assert {r["game_minutes"] for r in _fbcyl_rows(period, durations)} == {minutes}


def test_the_package_of_the_live_app_reads_the_same_pace():
    """The package (``pace_per_40`` and the prior of the win probability) took the box estimate over the elapsed time of the replay: the pace of a game is now ``game_pace``."""
    from src.live_prep.package_builder import SeasonAccumulator

    game = _real_feb()
    acc = SeasonAccumulator()
    acc.add_game(copy.deepcopy(game))
    [(_, pace)] = acc.pace_log
    assert pace == pytest.approx(game_pace(game))


@pytest.mark.parametrize("stored", [True, False], ids=["with DERIVED", "without DERIVED"])
def test_the_package_reads_the_pace_from_what_its_projection_brings_regression(stored):
    """The package reads its games from Mongo with ``game_sources.FEB_PROJECTION``: the pace of a projected game is the one of the whole game (the stored ``DERIVED`` the web
    reads, or the same estimate of the box when the game has none)."""
    from src.live_prep.game_sources import FEB_PROJECTION
    from tests.test_inout_onoff import _project

    game = _real_feb() if stored else json.loads(gzip.decompress((FIXTURES / "onoff" / "feb_2536901.json.gz").read_bytes()))
    assert game_pace(_project(game, FEB_PROJECTION)) == pytest.approx(game_pace(game))
