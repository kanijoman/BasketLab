"""The seeds the web starts the ratings of a competition from (#1168): for every regular league of the ladder of FEB that is published, ``{team id: [rating, variance]}`` of the teams that have a seed, from
the games before its season (``season_seed``), over the REAL leagues of ``fixtures/season_seeds.json.gz`` read through the archive the carry-over tests use."""
import pytest

from src.live_prep.season_seed import CARRY_VARIANCE, P0, seeds_for
from src.local_data.seeds_export import SEEDS_FORMAT, season_seeds
from test_live_prep_game_sources import Handler
from test_live_prep_season_seeds import RAW, _archive
from test_season_seed import HISTORY

C2026 = "PRIMERA_FEB_2026_2027_Liga_Regular_Único"
C2025 = "PRIMERA_FEB_2025_2026_Liga_Regular_Único"
FIRST = "PRIMERA_FEB_2022_2023_Liga_Regular_Único"


@pytest.fixture(scope="module")
def published():
    handler = Handler(_archive())
    return season_seeds(handler, [C2026, C2025, FIRST, "COPA_ESPAÑA_2025_2026_Liga_Regular_A", "FBCYL_1ª_FASE-GRUPO_A-1_2026_"])


def _teams(name):
    item = next(i for i in RAW if i["collection"] == name)
    return {t: c for h, a, hc, ac, *_ in item["games"] for t, c in ((h, hc), (a, ac)) if c}


def test_only_the_regular_leagues_of_the_ladder_that_have_something_to_say_are_published(published):
    assert set(published) == {C2026, C2025}                    # the first season of the archive has no season before it; a cup and FBCYL are not of the ladder


def test_the_payload_says_its_collection_and_gives_a_rating_and_a_variance_per_team(published):
    payload = published[C2026]
    assert payload["format"] == SEEDS_FORMAT and payload["collection"] == C2026 and payload["league"] == "feb"
    assert payload["teams"] and all(len(v) == 2 and v[1] in (CARRY_VARIANCE, P0) for v in payload["teams"].values())


def test_every_seeded_team_is_a_team_of_the_competition_and_has_the_seed_of_its_code(published):
    seeds = seeds_for(HISTORY, "M", 2, 2026)
    teams = _teams(C2026)
    payload = published[C2026]["teams"]
    assert set(payload) <= set(teams)
    for team, (rating, variance) in payload.items():
        assert (rating, variance) == pytest.approx(seeds.seed_for(teams[team]))


def test_a_team_that_stays_is_surer_than_one_that_changed_division(published):
    variances = {v[1] for v in published[C2026]["teams"].values()}
    assert CARRY_VARIANCE in variances


def test_the_previous_season_is_published_too_with_the_games_before_it(published):
    seeds = seeds_for(HISTORY, "M", 2, 2025)
    teams = _teams(C2025)
    assert {t: tuple(v) for t, v in published[C2025]["teams"].items()} == {t: pytest.approx(seeds.seed_for(c)) for t, c in teams.items() if seeds.seed_for(c)}


def test_a_failing_archive_publishes_nothing():
    class Broken:
        repository = None

    assert season_seeds(Broken(), [C2026]) == {}
