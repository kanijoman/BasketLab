"""The seeds of the criterion of 02/12/2026 in the live packages (#1168, #1169): a team that was promoted, relegated or is new starts with the mean of its kind, the ones that stay keep the final rating of the
year before (#825). The real game of FEB with the two teams under the codes the case needs, and the archive read through the same ``Handler`` the carry-over tests use, with the REAL leagues of
``fixtures/season_seeds.json.gz``."""
import copy
import gzip
import json
from pathlib import Path

import pytest

from src.live_prep.package_builder import SeasonAccumulator
from src.live_prep.round_packages import build_round_packages_from_db
from src.live_prep.season_carry import Carry, carry_for
from src.live_prep.season_seed import CompetitionSeeds, seeds_for
from src.live_prep.team_rating import CARRY_VARIANCE, P0, TeamRatings
from test_live_prep_game_sources import Handler
from test_season_seed import HISTORY

A, B = "982047", "981204"
RAW = json.loads(gzip.decompress((Path(__file__).resolve().parent / "fixtures" / "season_seeds.json.gz").read_bytes()).decode("utf-8"))
CHALLENGE = "LF_CHALLENGE_2025_2026_Liga_Regular_Único"


def margin_of(doc):
    from src.live_core.engine import LiveEngine

    snap = LiveEngine().update(doc)
    return snap["score"][A] - snap["score"][B]


def with_codes(doc, home, away):
    out = copy.deepcopy(doc)
    out["HEADER"]["TEAM"][0]["teamCode"], out["HEADER"]["TEAM"][1]["teamCode"] = home, away
    return out


class TestTheAccumulator:
    seeds = CompetitionSeeds(2, {}, {"PROMOTED": 3, "RELEGATED": 1}, {"promoted": -4.0, "relegated": 3.0, "new": 1.5})

    def _expected(self, doc, home_seed, away_seed):
        reference = TeamRatings()
        for team, seed in ((A, home_seed), (B, away_seed)):
            if seed:
                reference.seed(team, *seed)
        reference.update(A, B, margin_of(doc))
        return reference

    @pytest.mark.parametrize("home, away, seed_home, seed_away", [
        ("PROMOTED", "RELEGATED", (-4.0, P0), (3.0, P0)),
        ("NEVER-SEEN", "PROMOTED", (1.5, P0), (-4.0, P0)),
    ])
    def test_a_team_from_another_division_starts_with_the_mean_of_its_kind_and_the_variance_of_a_team_never_seen(self, feb_game_doc, home, away, seed_home, seed_away):
        doc = with_codes(feb_game_doc, home, away)
        acc = SeasonAccumulator(seeds=self.seeds)
        acc.add_game(doc)
        reference = self._expected(doc, seed_home, seed_away)
        for team in (A, B):
            assert acc.ratings.rating(team) == pytest.approx(reference.rating(team))
            assert acc.ratings.variance(team) == pytest.approx(reference.variance(team))

    def test_a_team_that_stays_keeps_the_carry_of_last_season_and_the_other_gets_its_kind(self, feb_game_doc):
        doc = with_codes(feb_game_doc, "STAYER", "PROMOTED")
        acc = SeasonAccumulator(carry={"STAYER": 6.0}, seeds=self.seeds)
        acc.add_game(doc)
        reference = self._expected(doc, (6.0, CARRY_VARIANCE), (-4.0, P0))
        assert acc.ratings.rating(A) == pytest.approx(reference.rating(A)) and acc.ratings.rating(B) == pytest.approx(reference.rating(B))

    def test_without_seeds_everything_is_as_it_was(self, feb_game_doc):
        doc = with_codes(feb_game_doc, "PROMOTED", "RELEGATED")
        plain, empty = SeasonAccumulator(), SeasonAccumulator(seeds=CompetitionSeeds(2, {}, {}, {}))
        for acc in (plain, empty):
            acc.add_game(doc)
        assert plain.ratings.known() == empty.ratings.known()

    def test_a_kind_without_a_mean_starts_at_zero(self, feb_game_doc):
        doc = with_codes(feb_game_doc, "PROMOTED", "NEVER-SEEN")
        acc = SeasonAccumulator(seeds=CompetitionSeeds(2, {}, {"PROMOTED": 3}, {"promoted": -4.0}))
        acc.add_game(doc)
        reference = self._expected(doc, (-4.0, P0), None)
        assert acc.ratings.rating(B) == pytest.approx(reference.rating(B))

    def test_the_seed_does_not_override_what_the_season_already_taught(self, feb_game_doc):
        doc = with_codes(feb_game_doc, "PROMOTED", "RELEGATED")
        acc = SeasonAccumulator(seeds=self.seeds)
        acc.add_game(doc)
        after = acc.ratings.rating(A)
        acc.add_game(doc)                                         # the same two teams again: they are not seeded a second time
        reference = self._expected(doc, (-4.0, P0), (3.0, P0))
        reference.update(A, B, margin_of(doc))
        assert after == pytest.approx(self._expected(doc, (-4.0, P0), (3.0, P0)).rating(A)) and acc.ratings.rating(A) == pytest.approx(reference.rating(A))


def _archive():
    """The real fixture as the archive holds it: a collection per group, a document per game with only what the carry reads."""
    world = {}
    for item in RAW:
        world[item["collection"]] = [{"_id": f"{i:05d}", "HEADER": {"starttime": start, "TEAM": [{"id": h, "pts": str(hp), "teamCode": hc}, {"id": a, "pts": str(ap), "teamCode": ac}]}}
                                     for i, (h, a, hc, ac, hp, ap, start) in enumerate(item["games"])]
    return world


class TestWhatTheArchiveGives:
    handler = Handler({k: v for k, v in _archive().items() if not k.startswith("LF_CHALLENGE_2026")})
    carry = carry_for(handler, CHALLENGE)

    def test_the_seeds_are_those_of_the_games_before_the_season(self):
        assert self.carry.seeds == seeds_for([g for g in HISTORY if g.season < 2025], "F", 2, 2025)

    def test_the_ratings_of_the_teams_that_stay_are_the_ones_the_carry_always_gave(self):
        assert self.carry.ratings and set(self.carry.ratings) == set(self.carry.seeds.stay)
        for code, rating in self.carry.ratings.items():
            assert self.carry.seeds.stay[code] == pytest.approx(rating, abs=1e-9)

    def test_a_competition_outside_the_ladder_has_no_seeds_but_keeps_its_carry(self):
        outside = Handler({"LIGA_U_2024_2025_Liga_Regular_A": [{"_id": 1, "HEADER": {"starttime": "05-10-2024 - 12:00", "TEAM": [{"id": "1", "pts": "80", "teamCode": "X"}, {"id": "2", "pts": "70", "teamCode": "Y"}]}}]})
        carry = carry_for(outside, "LIGA_U_2025_2026_Liga_Regular_A")
        assert carry.seeds is None and set(carry.ratings) == {"X", "Y"}

    def test_a_failing_history_loses_only_the_seeds_not_the_carry_of_last_season(self, monkeypatch):
        from src.live_prep import season_carry

        def broken(*args, **kwargs):
            raise RuntimeError("an old collection cannot be read")

        monkeypatch.setattr(season_carry, "history_for", broken)
        carry = carry_for(self.handler, CHALLENGE)
        assert carry.seeds is None and carry.ratings and carry.ids

    def test_a_failing_archive_gives_nothing(self):
        class Broken:
            repository = None

        assert carry_for(Broken(), CHALLENGE) == Carry({}, {}, None)

    def test_the_round_packages_start_the_teams_that_changed_division_from_the_mean_of_their_kind(self, feb_game_doc):
        promoted = next(code for code, level in self.carry.seeds.prior_levels.items() if level > 2 and code not in self.carry.seeds.stay)
        assert self.carry.seeds.seed_for(promoted) is not None
        game = with_codes(feb_game_doc, promoted, next(iter(self.carry.seeds.stay)))
        game["HEADER"]["starttime"] = "04-10-2025 - 12:00"
        world = {**_archive(), CHALLENGE: [game]}
        match = {"code": "m2", "start": None, "round": 2, "home": {"id": A, "name": "A"}, "away": {"id": B, "name": "B"}}
        seeded = build_round_packages_from_db(Handler(world), CHALLENGE, [match], season="2025-2026")[0]["package"]
        plain = build_round_packages_from_db(Handler({CHALLENGE: [game]}), CHALLENGE, [match], season="2025-2026")[0]["package"]
        gap = lambda package: package.baselines["net_rtg_prior"] if hasattr(package, "baselines") else package.tables["baselines"]["net_rtg_prior"]
        assert gap(seeded) != gap(plain)
