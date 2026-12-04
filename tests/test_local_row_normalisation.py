"""The team rows of the contract say explicitly what every consumer used to work out on its own (#1164).

FEB and FBCYL rows meant different things by the same field: FEB's ``possessions`` are per 40 minutes and FBCYL's are the real count, and the readers (``aggregateTeams.ts``, ``evolution.ts``,
``gameLog.ts``, ``market/advanced.py``) told the leagues apart by a FBCYL row having ``fouls``. ``export.py`` now writes in every team row its ``league``, the real possessions and the possessions
per 40 minutes of both sides, and the total rebounds (FEB: defensive plus offensive; FBCYL: the total its box reports). ``possessions`` stays as it was (the contract only grows). The figures
are the ones the readers computed, in the same order of operations, so no table changes a digit.
"""
import sys
from pathlib import Path

import pytest
from db_helpers import new_mock_db

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import fbcyl_games  # noqa: E402
import games  # noqa: E402
from src.local_data.export import export_collection  # noqa: E402

FEB = "L_F_-2_2025_2026_Liga_Regular_B"
FBCYL = "FBCYL_1ª_FASE-GRUPO_A-1_2026_"


@pytest.fixture(scope="module")
def payloads():
    db = new_mock_db("normalised_rows")
    db[FEB].insert_many(games.build_games())
    db[FBCYL].insert_many(fbcyl_games.build_games())
    return export_collection(db[FEB], FEB), export_collection(db[FBCYL], FBCYL)


def test_every_team_row_says_its_league(payloads):
    feb, fbcyl = payloads
    assert {r["league"] for r in feb["team_rows"]} == {"feb"} and {r["league"] for r in fbcyl["team_rows"]} == {"fbcyl"}


def test_feb_rows_carry_the_real_possessions_and_keep_the_per_40_ones(payloads):
    feb, _ = payloads
    overtime = [r for r in feb["team_rows"] if r["game_minutes"] > 40]
    assert overtime                                                     # the league of the vectors has a game with overtime: the case where the two differ
    for r in feb["team_rows"]:
        assert r["possessions_per_40"] == r["possessions"] and r["opponent_possessions_per_40"] == r["opponent_possessions"]
        assert r["real_possessions"] == r["possessions"] * (r["game_minutes"] / 40)
        assert r["opponent_real_possessions"] == r["opponent_possessions"] * (r["game_minutes"] / 40)
    assert all(r["real_possessions"] > r["possessions"] for r in overtime)


def test_fbcyl_rows_carry_their_real_count_and_the_pace_per_40_minutes_played(payloads):
    _, fbcyl = payloads
    for r in fbcyl["team_rows"]:
        assert r["real_possessions"] == r["possessions"] and r["opponent_real_possessions"] == r["opponent_possessions"]
        assert r["possessions_per_40"] == r["possessions"] * (40 / r["game_minutes"])
        assert r["opponent_possessions_per_40"] == r["opponent_possessions"] * (40 / r["game_minutes"])


def test_the_total_rebounds_are_explicit_in_both_leagues(payloads):
    feb, fbcyl = payloads
    assert all(r["total_rebounds"] == r["def_rebounds"] + r["off_rebounds"] for r in feb["team_rows"])
    assert all(r["opponent_total_rebounds"] == r["opponent_def_rebounds"] + r["opponent_off_rebounds"] for r in feb["team_rows"])
    assert all(isinstance(r["total_rebounds"], int) and isinstance(r["opponent_total_rebounds"], int) for r in fbcyl["team_rows"])   # FBCYL keeps the total of its box
