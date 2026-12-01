"""The bio by the MOST RECENT season (decision of 01/12/2026; it replaces the closest season of #996 and «FEB wins» of #979): height, position and nationality change with the years (a
cadet grows, plays elsewhere, uses another passport), so every row of a person takes, field by field, the value of the latest season that says it, whatever the source (FEB roster or a
linked external player) and whatever the season of the row: a height of a minibasket championship gives way to a later one. A tie (the same season) goes to the same team, then to the
source of higher priority; a value with no season is the last resort. The date of birth never changes: a different one is flagged (``bio_conflict``), never averaged. All
the different nationalities are reported (``nationalities``), ``nationality`` being the first. Built from the same rows ``attach_bio`` gets in production."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.market.external_bio import external_bio  # noqa: E402
from src.market.season_rows import attach_bio  # noqa: E402


def _row(person="feb:1", team="10"):
    return {"person_id": person, "team_id": team, "league": "feb", "name": "A. B C"}


def _roster(season="2025", team="10", **over):
    return {"person_id": "feb:1", "season": season, "team_id": team, "name": "ANA BEATRIZ CASTRO", "birth": "2004-05-06", "height": None, "position": None, "nationality": None, **over}


def _ext(season, **over):
    return {"source": "fiba", "season": season, "birth": None, "height": None, "nationality": None, **over}


def _one(roster, external, season="2025"):
    (row,) = attach_bio([_row()], roster, season, external={"feb:1": external} if external else None)
    return row


class TestMostRecentSeason:
    def test_a_more_recent_external_value_beats_an_older_feb_one(self):
        row = _one([_roster("2023", height=170)], [_ext("2025", height="185")])
        assert row["height"] == 185 and row["bio_from"]["height"] == "fiba:2025"

    def test_an_older_external_value_loses_to_a_closer_feb_one(self):
        row = _one([_roster("2025", team="11", height=181)], [_ext("2021", height="170")])
        assert row["height"] == 181 and row["bio_from"]["height"] == "2025:11"

    def test_the_latest_season_wins_even_over_the_roster_of_the_season_and_team_of_an_older_row(self):
        row = _one([_roster("2023", height=170), _roster("2025", team="11", height=180)], [], season="2023")
        assert row["height"] == 180 and row["bio_from"]["height"] == "2025:11"

    def test_far_data_is_used_when_nothing_is_closer(self):
        row = _one([], [_ext("2015", height="170")], season="2025")
        assert row["height"] == 170 and row["bio_from"]["height"] == "fiba:2015"

    def test_the_later_season_wins_and_a_tie_goes_to_the_same_team_then_the_source_priority(self):
        later = _one([_roster("2024", team="10", position="Base"), _roster("2026", team="11", position="Pívot")], [])
        assert later["position"] == "Pívot"                                                 # the closest season used to keep Base (same team, one season away each)
        same_team = _one([_roster("2026", team="10", position="Base"), _roster("2026", team="11", position="Pívot")], [])
        assert same_team["position"] == "Base"                                              # the same season: the team of the row (10)
        priority = _one([_roster("2024", team="11", position="Base")], [_ext("2024", position="Pívot")])
        assert priority["position"] == "Base"                                               # FEB before FIBA in the same season

    def test_the_own_roster_of_the_season_and_team_still_wins_and_leaves_no_trace(self):
        row = _one([_roster("2025", position="Base")], [_ext("2025", position="Pívot")])
        assert row["position"] == "Base" and row["bio_from"] == {}

    def test_position_is_closest_too(self):
        row = _one([_roster("2023", position="Base")], [_ext("2025", position="Escolta")])
        assert row["position"] == "Escolta"


class TestBirth:
    def test_birth_is_immutable_and_a_different_date_is_flagged_not_averaged(self):
        row = _one([_roster("2025", birth="2004-05-06")], [_ext("2025", birth="2004-05-07")])
        assert row["birth"] == "2004-05-06" and row["bio_conflict"] == ["birth"]

    def test_the_same_date_is_no_conflict_and_no_candidate_says_nothing(self):
        assert _one([_roster()], [_ext("2025", birth="2004-05-06")])["bio_conflict"] == []
        assert attach_bio([_row("fbcyl:u1")], [], "2025")[0]["bio_conflict"] == []


class TestNationalities:
    def test_every_different_passport_is_reported_and_the_first_is_the_closest(self):
        row = _one([_roster("2025", nationality="ESPAÑA")], [_ext("2023", nationality="SLO"), _ext("2022", nationality="ESP")])
        assert row["nationalities"] == ["ESPAÑA", "ESLOVENIA"] and row["nationality"] == "ESPAÑA"

    def test_the_same_country_written_two_ways_is_one_nationality_and_never_a_conflict(self):
        row = _one([_roster("2025", nationality="ESPAÑA")], [_ext("2025", nationality="ESP")])
        assert row["nationalities"] == ["ESPAÑA"] and row["bio_conflict"] == []

    def test_a_closer_passport_comes_first_even_from_another_source(self):
        row = _one([_roster("2020", nationality="ESPAÑA")], [_ext("2025", nationality="SLO")])
        assert row["nationality"] == "ESLOVENIA" and row["nationalities"] == ["ESLOVENIA", "ESPAÑA"]

    def test_nobody_says_it_is_empty_not_a_guess(self):
        row = _one([_roster()], [])
        assert row["nationality"] is None and row["nationalities"] == []


class TestExternalBioPerSeason:
    def _game(self, season, **p):
        return {"_season": season, "BOXSCORE": {"TEAM": [{"PLAYER": [dict({"id": "fiba:1", "birth": "2008-05-05", "height": "190", "nationality": "ESP"}, **p)]}]}}

    def test_one_candidate_per_season_with_what_that_season_says(self):
        found = external_bio([self._game("2023", height="185"), self._game("2025", height="190", nationality="SLO")], {"fiba:1": "feb:1"})["feb:1"]
        assert [(c["season"], c["height"], c["nationality"]) for c in found] == [("2023", "185", "ESP"), ("2025", "190", "SLO")]

    def test_the_answer_does_not_depend_on_the_order_of_the_games(self):
        games = [self._game(s, height=h) for s, h in (("2023", "185"), ("2025", "190"), ("2025", "191"), ("2024", "188"))]
        expected = external_bio(games, {"fiba:1": "feb:1"})
        random.Random(7).shuffle(games)
        assert external_bio(games, {"fiba:1": "feb:1"}) == expected


class TestHeightNeverDecreases:
    """Decision of 01/12/2026 after measuring real data (173 players with a FEB and a FIBA height: FEB repeats the same height in every season for 78 % of them, so its season does not date the
    measure, and the latest value was lower than an earlier one for 17 %): the height is the HIGHEST any source says, in any season."""

    def test_a_stale_feb_height_of_a_later_season_gives_way_to_a_higher_one(self):
        row = _one([_roster("2026", height=170)], [_ext("2025", height="185")], season="2026")
        assert row["height"] == 185 and row["bio_from"]["height"] == "fiba:2025"

    def test_the_highest_of_its_own_rosters_wins_and_the_own_one_leaves_no_trace_when_it_is_the_highest(self):
        assert _one([_roster("2025", height=181), _roster("2023", team="11", height=185)], [])["height"] == 185
        own = _one([_roster("2025", height=190)], [_ext("2025", height="188")])
        assert own["height"] == 190 and "height" not in own["bio_from"]
