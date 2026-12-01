"""The minimum populations, one registry with names (#1159): «who counts» was decided in four places with four rules —the rankings (half of the median volume, ``rankingMinimum.ts``), the
quartiles of the individual scouting (three games, ``playerQuartiles.ts`` and ``PlayerStatsService``), Talent (minutes, a third of the games of the team and three games, ``profile.py``) and the
league of the live engine (300 seconds, ``package_builder.py``)—. ``config/populations.json`` names each policy once, Python (``src/stats/populations.py``) and TypeScript
(``lib/populations.ts``) read it, and the web says each one with its own values. The values are the ones they had (decision of 26/11/2026)."""
from fractions import Fraction

import pytest

from src.stats.populations import policy


@pytest.mark.parametrize("name, field, value", [
    ("ranking", "share_of_median", 0.5), ("ranking", "median_min_games", 3), ("quartiles", "min_games", 3),
    ("talent", "min_minutes_per_game", 10), ("talent", "min_team_games_share", [1, 3]), ("talent", "min_games", 3), ("live_league", "min_seconds", 300),
])
def test_each_policy_keeps_the_values_it_had(name, field, value):
    assert policy(name)[field] == value


def test_the_consumers_of_python_read_their_policy_from_the_registry():
    from src.live_prep import package_builder
    from src.market import profile

    talent = policy("talent")
    assert (profile.MIN_MINUTES_PER_GAME, profile.MIN_TEAM_GAMES_SHARE, profile.MIN_GAMES) == (talent["min_minutes_per_game"], Fraction(*talent["min_team_games_share"]), talent["min_games"])
    assert package_builder.MIN_LEAGUE_SECONDS == policy("live_league")["min_seconds"]


def test_an_unknown_policy_is_an_error_not_a_default():
    with pytest.raises(KeyError):
        policy("nadie")
