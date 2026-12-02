"""The seeds of the ratings at the start of a season (#1168, #1169): REAL regular leagues of FEB (``fixtures/season_seeds.json.gz``: LF Endesa, LF Challenge, L.F.-2, Primera FEB, Segunda FEB and two groups
of Tercera FEB, 2022/23 to 2026/27, with the ``teamCode`` of each team: 8,001 games).

The criterion (02/12/2026, measured on 9,709 games from game 1): a team that stays starts with its final rating of the year before, centred on its group; a team that was promoted, relegated or
is new starts with the mean of its kind in the previous seasons (at least three cases); a season never sees its own games.
"""
import gzip
import json
import math
from pathlib import Path

import pytest

from src.live_prep import season_seed
from src.live_prep.season_seed import (CARRY_VARIANCE, MIN_CASES, P0, Game, arrival_offsets, final_ratings, group_of, kind_of, ladder, parse_collection, seeds_for)
from src.live_prep.team_rating import TeamRatings

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "season_seeds.json.gz"
RAW = json.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))


def _groups():
    out = []
    for item in RAW:
        game_rows = [Game(h, a, hc, ac, hp, ap) for h, a, hc, ac, hp, ap, _ in item["games"]]
        group = group_of(item["collection"], game_rows)
        if group:
            out.append(group)
    return out


HISTORY = _groups()
FIRST, LAST = 2022, 2025


def _until(season):
    return [g for g in HISTORY if g.season < season]


class TestTheLadder:
    def test_the_divisions_are_the_ones_of_the_catalogue(self):
        assert ladder()["LF_ENDESA"] == ("F", 1) and ladder()["L_F_-2"] == ("F", 3)
        assert ladder()["PRIMERA_FEB"] == ("M", 2) and ladder()["TERCERA_FEB"] == ("M", 4)

    @pytest.mark.parametrize("name, parsed", [
        ("PRIMERA_FEB_2025_2026_Liga_Regular_Único", ("M", 2, 2025, "Único")),
        ("L_F_-2_2024_2025_Liga_Regular_B", ("F", 3, 2024, "B")),
        ("TERCERA_FEB_2023_2024_Liga_Regular_A-A", ("M", 4, 2023, "A-A")),
    ])
    def test_a_regular_league_of_the_ladder_says_its_gender_level_season_and_group(self, name, parsed):
        assert parse_collection(name) == parsed

    @pytest.mark.parametrize("name", ["PRIMERA_FEB_2025_2026_Playoff_Ascenso", "COPA_ESPAÑA_2025_2026_Liga_Regular_A", "FBCYL_1ª_FASE-GRUPO_A-1_2026_", "PRIMERA_FEB_2025_2027_Liga_Regular_A", "LIGA_U_2025_2026_Liga_Regular_A", "nada"])
    def test_anything_else_is_not_part_of_it(self, name):
        assert parse_collection(name) is None

    def test_every_real_collection_of_the_fixture_is_of_the_ladder(self):
        assert len(HISTORY) == len(RAW) == 45


class TestTheKinds:
    @pytest.mark.parametrize("level, prior, kind", [(2, 2, "stay"), (2, 3, "promoted"), (2, 4, "promoted"), (3, 2, "relegated"), (2, None, "new"), (1, 3, "promoted")])
    def test_a_team_is_what_the_division_it_came_from_says(self, level, prior, kind):
        assert kind_of(level, prior) == kind


class TestTheFinalRatings:
    def test_are_centred_on_the_group_and_belong_to_the_teams_with_a_code(self):
        group = next(g for g in HISTORY if g.season == 2024 and g.level == 2 and g.gender == "M")
        ratings = final_ratings(group)
        assert len(ratings) == 18 or len(ratings) > 15
        assert sum(ratings.values()) == pytest.approx(0.0, abs=1e-9)

    def test_are_the_production_kalman_over_the_games_of_the_group(self):
        group = next(g for g in HISTORY if g.season == 2024 and g.gender == "F" and g.level == 1)
        kalman = TeamRatings()
        codes = {}
        for game in group.games:
            kalman.update(game.home, game.away, game.home_points - game.away_points)
            codes[game.home], codes[game.away] = game.home_code, game.away_code
        mean = sum(kalman.known().values()) / len(kalman.known())
        ratings = final_ratings(group)
        for team, code in codes.items():
            assert ratings[code] == pytest.approx(kalman.rating(team) - mean, abs=1e-9)

    def test_the_best_rated_team_is_among_the_three_with_the_most_wins(self):
        group = next(g for g in HISTORY if g.season == 2023 and g.gender == "M" and g.level == 2)
        wins = {}
        for g in group.games:
            code = g.home_code if g.home_points > g.away_points else g.away_code
            wins[code] = wins.get(code, 0) + 1
        ratings = final_ratings(group)
        best = max(ratings, key=ratings.get)
        assert best in sorted(wins, key=wins.get, reverse=True)[:3]

    def test_the_centring_is_over_the_teams_with_a_code_as_the_carry_of_the_live_packages_does(self):
        """A group where some team has no code: the mean is the one of the teams that have it (``season_carry`` centres the same way), so the web and the live packages seed the same number."""
        games = (Game("1", "2", "A", "B", 80, 70), Game("2", "3", "B", None, 60, 75), Game("3", "1", None, "A", 71, 70), Game("1", "3", "A", None, 90, 60))
        ratings = final_ratings(season_seed.GroupSeason("M", 2, 2024, "A", games))
        assert set(ratings) == {"A", "B"} and sum(ratings.values()) == pytest.approx(0.0, abs=1e-9)

    def test_a_game_without_code_leaves_that_team_out_but_still_counts_for_the_rest(self):
        games = (Game("1", "2", "A", "B", 80, 70), Game("2", "3", None, "C", 60, 75), Game("3", "1", "C", "A", 71, 70))
        group = season_seed.GroupSeason("M", 2, 2024, "A", games)
        assert set(final_ratings(group)) == {"A", "B", "C"}
        assert set(final_ratings(season_seed.GroupSeason("M", 2, 2024, "A", (Game("1", "2", "A", None, 80, 70),)))) == {"A"}


class TestTheArrivalOffsets:
    offsets = arrival_offsets(_until(LAST))

    def test_the_promoted_start_below_the_mean_of_their_new_division(self):
        promoted = {cell: v for cell, v in self.offsets.items() if cell[2] == "promoted"}
        assert len(promoted) >= 3 and all(v < 0 for v in promoted.values())

    def test_a_mean_is_the_mean_of_the_centred_final_ratings_of_the_teams_of_that_kind_in_their_new_group(self):
        """Worked by hand for the promoted of L.F.-2 to LF Challenge in 2023/24 and 2024/25."""
        values = []
        for season in (2023, 2024):
            before = {c: g.level for g in HISTORY if g.season == season - 1 and g.gender == "F" for c in final_ratings(g)}
            for g in HISTORY:
                if g.season == season and g.gender == "F" and g.level == 2:
                    values += [r for code, r in final_ratings(g).items() if before.get(code) == 3]
        assert len(values) >= MIN_CASES
        assert self.offsets[("F", 2, "promoted")] == pytest.approx(sum(values) / len(values), abs=1e-9)

    def test_a_kind_with_fewer_than_three_cases_has_no_mean(self):
        cases = {}
        for season in range(FIRST + 1, LAST):
            for gender in ("M", "F"):
                before = {c for g in HISTORY if g.season == season - 1 and g.gender == gender for c in final_ratings(g)}
                prior_level = {c: g.level for g in HISTORY if g.season == season - 1 and g.gender == gender for c in final_ratings(g)}
                for g in HISTORY:
                    if g.season == season and g.gender == gender:
                        for code in final_ratings(g):
                            kind = kind_of(g.level, prior_level.get(code)) if code in before else "new"
                            if kind != "stay":
                                cases[(gender, g.level, kind)] = cases.get((gender, g.level, kind), 0) + 1
        assert {cell for cell, n in cases.items() if n < MIN_CASES}.isdisjoint(self.offsets)
        assert {cell for cell, n in cases.items() if n >= MIN_CASES} <= set(self.offsets)

    def test_a_season_never_sees_itself_no_leak(self):
        """The offsets for a season are the same whether the games of that season and the later ones are in the history or not."""
        for season in (2024, 2025):
            assert seeds_for(HISTORY, "M", 2, season) == seeds_for(_until(season), "M", 2, season)
            assert seeds_for(HISTORY, "F", 1, season) == seeds_for(_until(season), "F", 1, season)

    def test_the_first_season_without_a_previous_one_has_no_offsets(self):
        assert arrival_offsets([g for g in HISTORY if g.season == FIRST]) == {}
        assert arrival_offsets([]) == {}

    def test_does_not_depend_on_the_order_of_the_history(self):
        reversed_offsets = arrival_offsets(list(reversed(_until(LAST))))
        assert reversed_offsets.keys() == self.offsets.keys()
        assert all(reversed_offsets[k] == pytest.approx(v, abs=1e-9) for k, v in self.offsets.items())


class TestTheSeedsOfACompetition:
    seeds = seeds_for(HISTORY, "M", 2, 2025)

    def test_a_team_that_stays_starts_with_its_final_rating_of_last_season_and_the_variance_of_the_carry(self):
        last = next(g for g in HISTORY if g.season == 2024 and g.gender == "M" and g.level == 2)
        code, rating = next(iter(final_ratings(last).items()))
        assert self.seeds.seed_for(code) == (pytest.approx(rating), CARRY_VARIANCE)

    def test_a_promoted_team_starts_with_the_mean_of_its_kind_and_the_variance_of_a_team_never_seen(self):
        promoted = next(code for code, level in self.seeds.prior_levels.items() if level > 2 and code not in self.seeds.stay)
        assert self.seeds.seed_for(promoted) == (self.seeds.offsets["promoted"], P0)

    def test_a_team_never_seen_in_the_ladder_is_new_and_has_the_mean_of_the_new_ones_when_there_is_one(self):
        if "new" in self.seeds.offsets:
            assert self.seeds.seed_for("a-code-nobody-has") == (self.seeds.offsets["new"], P0)
        else:
            assert self.seeds.seed_for("a-code-nobody-has") is None

    def test_a_kind_without_a_mean_starts_at_zero(self):
        empty = season_seed.CompetitionSeeds(2, {}, {"x": 3}, {})
        assert empty.seed_for("x") is None and empty.seed_for("y") is None

    def test_a_group_of_a_division_that_has_two_groups_is_centred_on_each(self):
        seeds = seeds_for(HISTORY, "F", 3, 2025)
        two = [g for g in HISTORY if g.season == 2024 and g.gender == "F" and g.level == 3]
        assert len(two) == 2 and set(seeds.stay) == {c for g in two for c in final_ratings(g)}
        for group in two:
            assert sum(final_ratings(group).values()) == pytest.approx(0.0, abs=1e-9)

    def test_the_carry_that_season_carry_already_gave_is_the_same_for_the_stayers(self):
        """The rating of a stayer is the one ``season_carry`` always gave it: the final Kalman of the previous season, centred per group."""
        group = next(g for g in HISTORY if g.season == 2024 and g.gender == "M" and g.level == 2)
        for code, rating in final_ratings(group).items():
            assert self.seeds.stay[code] == pytest.approx(rating, abs=1e-9)


class TestWhatItIsWorth:
    """The measure that decided the criterion, on the real fixture: log loss of the win probability from game 1, with the production Kalman and the family's sigma and home court."""

    SIGMA = {"M": 15.0, "F": 14.0}
    HOME = {"M": 7.0, "F": 5.0}

    @staticmethod
    def _phi(x):
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))

    def _loss(self, gender, season, seeded):
        total, n = 0.0, 0
        for level in (1, 2, 3, 4):
            seeds = seeds_for(HISTORY, gender, level, season) if seeded else None
            for group in (g for g in HISTORY if g.gender == gender and g.season == season and g.level == level):
                ratings = TeamRatings()
                for game in group.games:
                    for team, code in ((game.home, game.home_code), (game.away, game.away_code)):
                        seed = seeds.seed_for(str(code)) if seeds and code else None
                        if seed:
                            ratings.seed(team, *seed)
                    mu = ratings.rating(game.home) - ratings.rating(game.away) + self.HOME[gender] * 0.7
                    p = min(max(self._phi(mu / self.SIGMA[gender]), 1e-12), 1 - 1e-12)
                    y = 1.0 if game.home_points > game.away_points else 0.0
                    total += -(y * math.log(p) + (1 - y) * math.log(1 - p))
                    n += 1
                    ratings.update(game.home, game.away, game.home_points - game.away_points)
        return total / n

    @pytest.mark.parametrize("gender, margin", [("M", 0.002), ("F", 0.008)])
    def test_seeding_forecasts_better_than_starting_every_team_at_zero(self, gender, margin):
        """On average over the last two seasons of the fixture (the offsets of each one come from the seasons before it only: two transitions at most here, against four in the study that decided it)."""
        seasons = (2024, 2025)
        seeded = sum(self._loss(gender, season, True) for season in seasons) / 2
        plain = sum(self._loss(gender, season, False) for season in seasons) / 2
        assert seeded < plain - margin
