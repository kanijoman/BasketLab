"""Who a team leans on (issue #1449): the weight of a player, the mean of her share of the minutes, the points and the valuation of her team.

The user found the two players with most minutes too weak a definition of «clave» (29/12/2026). On 2,809 close finishes of the archive this weight picks two who make more of the points and of the
valuation of the finish than the two with most minutes, and it is as stable (docs/evaluaciones/2026-12-29_jugadora-clave.md).
"""
import gzip
import json
from pathlib import Path

import pytest

from src.live_core.engine import LiveEngine
from src.live_core.fbcyl_adapter import to_feb_document
from src.live_core.key_players import key_players, weights
from src.live_prep.package_builder import SeasonAccumulator
from tests.builders import OWN, RIVAL, Match

# seconds, points and valuation in a usual game: the ten make one of the team (12,000 s, 62 points, 68 of valuation). «d1» is the one who plays most and neither scores nor adds much
USUAL = {"g1": (1500, 14, 16), "w1": (1300, 12, 14), "b1": (1400, 8, 9), "d1": (1800, 4, 5), "g2": (1200, 5, 6),
         "w2": (900, 6, 5), "b2": (1000, 4, 5), "g3": (900, 4, 3), "d2": (1400, 3, 3), "b3": (600, 2, 2)}


def row(seconds, points, valuation, games=10):
    """A player of the package (``live_prep.package_builder``): the seconds per game and the rest per 40 minutes, with its three decimals."""
    return {"games": games, "avg_min": seconds, "val_per40": round(valuation * 2400 / seconds, 3),
            "impact40": {"pts": round(points * 2400 / seconds, 3), "orb": 1.5, "stl": 1.4, "ast": 3.5, "fg3m": 1.7, "fta": 3.5}}


SEASON = {pid: row(*usual) for pid, usual in USUAL.items()}
FIVE = ("g1", "w1", "b1", "d1", "w2")


def game(five=FIVE, scorers=None, until=2100):
    """A game of ours up to ``until`` in which ``scorers`` (all the five alike) make the baskets."""
    match = Match().lineup(OWN, five).lineup(RIVAL, ("r1", "r2", "r3", "r4", "r5"))
    for i, pid in enumerate(2 * tuple(scorers or five)):
        match.score(OWN, 2, at=100 + 20 * i, player=pid).score(RIVAL, 2, at=110 + 20 * i, player="r1")
    return match.miss(RIVAL, at=until, player="r1")


def top(match, season=SEASON, n=2, **kw):
    return key_players(match.snapshot(), OWN, season, n, **kw)


def test_the_weight_is_the_mean_of_her_share_of_the_minutes_the_points_and_the_valuation():
    """g1: 1500/12000, 14/62 and 16/68 in the season (0.195) and a fifth of everything today: (10 x 0.195 + 3 x 0.10 + 3 x 0.20) / 16."""
    assert weights(game().snapshot(), OWN, SEASON)["g1"] == pytest.approx(0.1784, abs=1e-4)


def test_the_order_of_the_rows_of_the_package_does_not_change_the_weights_regression():
    """The sums of decimals gave another last digit, and with it another first one of two players who are worth the same."""
    snapshot, rows = game().snapshot(), list(SEASON.items())
    found = [weights(snapshot, OWN, dict(rows[i:] + rows[:i])) for i in range(len(rows))]
    assert found == [found[0]] * len(rows)


def test_who_plays_most_is_not_key_if_she_does_not_make_the_points_or_the_valuation():
    assert max(SEASON, key=lambda pid: SEASON[pid]["avg_min"]) == "d1"
    assert top(game()) == ["g1", "w1"]


def test_a_good_night_of_a_reserve_does_not_make_her_key_but_carrying_the_team_does():
    assert top(game(scorers=("w2", "w2", "g1", "w1", "b1"))) == ["g1", "w1"]               # two of every five points
    assert top(game(scorers=("w2", "w2", "w2", "g1", "b1"))) == ["g1", "w2"]               # three, and w1 none after 35 minutes


def test_today_counts_by_what_has_been_played_of_the_match():
    """The rival's star is looked for from the first minute (#1456): the same three of every five points say nothing after five of them. g1: (10 x 0.195 + 3 x 0.10 + 3/7 x 0.20) / 13.43."""
    early = game(scorers=("w2", "w2", "w2", "g1", "b1"), until=300)
    assert top(early) == ["g1", "w1"]
    assert weights(game(until=300).snapshot(), OWN, SEASON)["g1"] == pytest.approx(0.1742, abs=1e-4)


def test_whoever_leaves_injured_early_gives_her_place_to_the_next_one():
    match = Match().lineup(OWN, FIVE).lineup(RIVAL, ("r1", "r2", "r3", "r4", "r5")).substitution(OWN, "w1", "g2", at=60)
    for i, pid in enumerate(2 * ("g1", "b1", "d1", "w2", "g2")):
        match.score(OWN, 2, at=100 + 20 * i, player=pid)
    assert top(match.miss(RIVAL, at=2100)) == ["g1", "b1"]


def test_only_who_plays_today_counts_and_a_debutante_does_with_what_she_does_today():
    match = game(five=("x1", "g2", "b1", "d1", "w2"), scorers=("x1", "x1", "x1", "b1", "g2"))        # g1 and w1 are not here
    found = weights(match.snapshot(), OWN, SEASON)
    assert set(found) == {"x1", "g2", "b1", "d1", "w2"}
    assert top(match) == ["x1", "b1"]


def test_two_games_weigh_less_than_a_season():
    """The same averages with two games and with ten: a few games say less, so she starts from what a reserve does."""
    few = weights(game().snapshot(), OWN, {**SEASON, "g1": row(*USUAL["g1"], games=2)})["g1"]
    assert few < weights(game().snapshot(), OWN, SEASON)["g1"]


REBOUNDER = {**SEASON, "b1": row(1400, 8, 30)}


def test_a_basic_scoresheet_leaves_the_valuation_out():
    """Without rebounds, assists or steals it only counts misses and fouls: in FBCYL it picked worse than the minutes."""
    assert top(game(), REBOUNDER) == ["b1", "g1"]
    assert top(game(), REBOUNDER, basic=True) == ["g1", "w1"]


def test_so_does_a_package_of_before_the_valuation():
    old = {pid: {k: v for k, v in player.items() if k != "val_per40"} for pid, player in REBOUNDER.items()}
    assert weights(game().snapshot(), OWN, old) == pytest.approx(weights(game().snapshot(), OWN, REBOUNDER, basic=True))


@pytest.mark.parametrize("season", [{}, {"g1": {"games": 0, "avg_min": 0}}, {"g1": {"avg_min": 1500}}], ids=["sin tabla", "sin partidos", "sin contar partidos"])
def test_without_a_season_nobody_is_key(season):
    assert top(game(), season) == []


def test_before_the_tip_off_nobody_is_key():
    assert top(Match().lineup(OWN, FIVE).lineup(RIVAL, ("r1", "r2", "r3", "r4", "r5"))) == []


@pytest.mark.parametrize("fixture", ["fbcyl_game_ok.json.gz", "fbcyl_game_basic_acta_overtime.json.gz"])
def test_the_rows_of_a_real_package_have_what_it_needs(fixture):
    """The package of one match and the match itself: the season and today say the same, so what the ones who play add up to is known, in the two teams."""
    raw = json.loads(gzip.decompress((Path(__file__).parent / "fixtures" / fixture).read_bytes()))
    document, basic = to_feb_document(raw), "basic" in fixture
    season = SeasonAccumulator()
    season.add_game(document)
    snap = LiveEngine().update(document)
    own, rival = list(season.players)
    tables = season.to_package("C", "2026", own, rival, None, None).tables
    for team, table in ((own, tables["players"]), (rival, tables["rival_players"])):
        found = weights(snap, team, table, basic=basic)
        assert set(found) == {pid for pid, p in snap["players"].items() if p["team_id"] == team and p["minutes"] > 0}
        assert sum(found.values()) == pytest.approx((snap["elapsed"] / 2400 + 3 * 0.10 * len(found) + 3) / 7, abs=0.01)
        assert basic or found != pytest.approx(weights(snap, team, table, basic=True), abs=1e-3)          # the valuation counts
