"""What the games and the rosters of FEB say of each person (#978): the sex and the categories she played in, which decide who can be the same person as a player of another source.

#1406: the sex came from ``_competition``, the label the page of the game had: 9,375 of the 26,267 games of the archive have an old one (``LIGA EBA``) or one with the round, and 4,050 persons had no sex. The
collection that holds the game says the competition the way the catalogue does.
"""
import json
from pathlib import Path

import pytest

from market_helpers import feb_game, roster, unwrap

from src.market.feb_persons import feb_competitions, feb_persons
from src.market.identity_link_fbcyl import link_fbcyl
from src.market.link_ages import age_fits
from src.services.competition_catalogue import DEFAULT_CATALOGUE

ROOT = Path(__file__).resolve().parents[1]
COMPETITIONS = feb_competitions(json.loads((ROOT / DEFAULT_CATALOGUE).read_text(encoding="utf-8"))["competitions"])


@pytest.fixture(scope="module")
def sample():
    return unwrap(json.loads((ROOT / "src" / "JSON_samples" / "feb_game.json").read_text(encoding="utf-8")))


def persons(sample, competition, collection="", rosters=()):
    return feb_persons([feb_game(sample, [(100, "A. ANTOLIN ORTIZ", "CLUB DISTINTO DEL TODO")], competition, collection)], rosters=rosters, competitions=COMPETITIONS)


def cadete(name="ALBA ANTOLIN ORTIZ", periods=(("U16", 2026),)):
    """A cadete girl of the season 2026/27 (born in 2010 or later), as ``fbcyl_players`` gives her."""
    return {"id": "fbcyl:a", "uuid": "a", "name": name, "names": [name], "clubs": ["CLUB DE CASTILLA"], "genders": ["F"], "age_groups": sorted({g for g, _ in periods}),
            "seasons": sorted({s for _, s in periods}), "periods": [list(p) for p in periods]}


class TestTheCompetitionOfAGame:
    @pytest.mark.parametrize("label, collection, sex, group, season", [
        ("LIGA EBA", "TERCERA_FEB_2021_2022_Liga_Regular_A-A", "M", "senior", 2021),               # the name the leagues had before
        ("LIGA LEB PLATA", "SEGUNDA_FEB_2022_2023_Liga_Regular_ESTE", "M", "senior", 2022),
        ("LF CHALLENGE - Liga Regular - N° Jor: 16 -", "LF_CHALLENGE_2023_2024_Liga_Regular_UNICO", "F", "senior", 2023),      # the page wrote the round after it
        ("L.F.-2 GRUPO B", "L_F_-2_2021_2022_LIGA_REGULAR_B", "F", "senior", 2021),
        ("CE SSAA Cadete Fem.", "CE_SSAA_Cadete_Fem_2020_2021_EF3A-3B_EF3A-3B", "F", "U16", 2020),       # played in September of 2021: the season is the one of the championship
    ])
    def test_the_collection_says_it_whatever_the_page_of_the_game_wrote_regression(self, sample, label, collection, sex, group, season):
        person = persons(sample, label, collection)["feb:100"]
        assert person["genders"] == [sex] and person["played"] == [[group, season]]

    def test_a_game_without_its_collection_is_read_by_its_label(self, sample):
        game = {**feb_game(sample, [(100, "A. ANTOLIN ORTIZ", "CLUB")], "PRIMERA FEB"), "_season": "2024"}
        person = feb_persons([game], competitions=COMPETITIONS)["feb:100"]
        assert person["genders"] == ["M"] and person["played"] == [["senior", 2024]]

    def test_a_competition_the_catalogue_does_not_have_says_nothing(self, sample):
        person = persons(sample, "TORNEO DE VERANO", "TORNEO_DE_VERANO_2024_2025_A")["feb:100"]
        assert person["genders"] == [] and person["played"] == []


class TestWhoCanBeHerWithoutADateOfBirth:
    """#1406: a person of FEB without a row in the rosters was a candidate of anybody: what she played and when also says how old she can be."""

    def test_a_senior_of_six_years_ago_is_not_a_cadete_of_today_regression(self, sample):
        old = persons(sample, "L.F.-2", "L_F_-2_2020_2021_LIGA_REGULAR_B")
        assert link_fbcyl(old, [cadete()]) == []

    def test_a_senior_of_today_can_be_a_cadete_who_plays_up(self, sample):
        assert link_fbcyl(persons(sample, "L.F.-2", "L_F_-2_2026_2027_LIGA_REGULAR_B"), [cadete()])[0]["feb"] == "feb:100"

    def test_a_junior_of_five_years_ago_is_not_a_cadete_of_today(self, sample):
        """Nobody plays a youth category more than four years before her own: a junior of 2021/22 had 12 years or more."""
        assert link_fbcyl(persons(sample, "C ESP CLUBES JR FEM", "C_ESP_CLUBES_JR_FEM_2021_2022_PRIMERA_FASE_A"), [cadete()]) == []

    def test_a_cadete_of_today_is_not_a_player_who_was_senior_long_ago_in_the_other_source_either(self, sample):
        young = persons(sample, "C ESP CLUBES CAD FEM", "C_ESP_CLUBES_CAD_FEM_2025_2026_PRIMERA_FASE_A")
        assert link_fbcyl(young, [cadete(periods=(("senior", 2019),))]) == []

    def test_the_date_of_birth_is_what_counts_when_there_is_one(self, sample):
        """The range of the games is a guess with tolerance; the roster has the date."""
        known = persons(sample, "L.F.-2", "L_F_-2_2026_2027_LIGA_REGULAR_B", rosters=[roster(100, "ALBA ANTOLIN ORTIZ", "1996-03-01")])
        assert link_fbcyl(known, [cadete()]) == []

    def test_the_age_is_evidence_only_with_a_date_of_birth(self):
        """What the games allow discards; it never corroborates: thousands of persons are of the right age."""
        player = cadete()
        assert age_fits(player, {"births": ["2011-09-09"], "played": []}) is True
        assert age_fits(player, {"births": [], "played": [["U16", 2026]]}) is None and age_fits(player, {"births": [], "played": []}) is None
        assert age_fits(player, {"births": [], "played": [["senior", 2020]]}) is False
        assert age_fits({**player, "periods": []}, {"births": ["1980-01-01"], "played": []}) is None
