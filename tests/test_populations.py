"""The minimum populations, one registry with names (#1159): «who counts» was decided in four places with four rules —the rankings (half of the median volume, ``rankingMinimum.ts``), the
quartiles of the individual scouting (three games, ``playerQuartiles.ts`` and ``PlayerStatsService``), Talent (minutes, a third of the games of the team and three games, ``profile.py``) and the
league of the live engine (300 seconds, ``package_builder.py``)—. ``config/populations.json`` names each policy once and Python (``src/stats/populations.py``) and TypeScript
(``lib/populations.ts``) read it. The values are the ones they had (decision of 26/11/2026).

The consumers are tested at the edge of their policy, with rows of real exports and a real game (review of #1235: not the constants, the behaviour): exactly the minimum counts, one
second less does not.
"""
import sys
from fractions import Fraction
from math import ceil
from pathlib import Path

import pytest
from db_helpers import new_mock_db

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_vectors.games import build_games  # noqa: E402
from src.live_prep.package_builder import SeasonAccumulator  # noqa: E402
from src.local_data.export import export_collection  # noqa: E402
from src.market.profile import played_enough  # noqa: E402
from src.market.season_rows import season_player_rows  # noqa: E402
from src.stats.populations import policy  # noqa: E402


def _season_rows():
    collection = new_mock_db("POPULATIONS")["LEAGUE"]
    collection.insert_many(build_games())
    return season_player_rows([("Liga", export_collection(collection, "LEAGUE"))])


def test_talent_counts_a_player_who_reaches_every_minimum_of_its_policy_and_not_one_a_second_short():
    talent = policy("talent")
    rows = _season_rows()
    team = rows[0]["team_id"]
    mates = [r for r in rows if r["team_id"] == team]
    team_games = max(r["games"] for r in mates)
    games = max(talent["min_games"], ceil(team_games * Fraction(*talent["min_team_games_share"])))
    assert games <= team_games
    edge = {**mates[0], "person_id": "feb:edge", "games": games, "minutes": talent["min_minutes_per_game"] * 60 * games}
    short = {**edge, "person_id": "feb:short", "minutes": edge["minutes"] - 1}
    fewer = {**edge, "person_id": "feb:fewer", "games": games - 1, "minutes": talent["min_minutes_per_game"] * 60 * (games - 1)}     # the minutes per game, one game short
    assert played_enough(mates + [edge, short, fewer])[-3:] == [True, False, False]


def test_the_league_of_the_live_engine_counts_a_player_with_the_seconds_of_its_policy_and_not_one_second_less(feb_game_doc):
    acc = SeasonAccumulator()
    acc.add_game(feb_game_doc)
    seconds = policy("live_league")["min_seconds"]
    edge, short = list(acc.league_players.values())[:2]
    edge.minutes, short.minutes = [seconds], [seconds - 1]
    counted = acc._league_players_with_minutes()
    assert edge in counted and short not in counted


def test_an_unknown_policy_is_an_error_not_a_default():
    with pytest.raises(KeyError):
        policy("nadie")
