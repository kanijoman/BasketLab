"""The ids of FEB that are one person (#1407): FEB gives a player another ``idPlayer`` now and then, and the box and the roster of a team do not always use the same one. Measured on the whole archive, 24/12/2026: 424
persons under two or more ids (447 ids too many), and each one had her career, her profile and her links cut in two.

What says that two ids are one person: the same full name and date of birth in the rosters, or the same team and season with the same name and a shirt number that does not say otherwise. Two ids that share a game
are two people, and so are two with a record of their own. The control are the 79 pairs of the archive with the same team, season and name key and two records with another full name or birth (brothers and sisters, most
of them): 77 played some game together, so an id with no record that never did is somebody else's only once in a while.
"""
import itertools
import json
from pathlib import Path

import pytest

from market_helpers import feb_game, roster, unwrap

from src.market.identity_link_feb import link_feb

ROOT = Path(__file__).resolve().parents[1]
SEASON = "L_F_-2_2024_2025_LIGA_REGULAR_B"
LATER = "L_F_-2_2025_2026_LIGA_REGULAR_B"
CLUB = "CLUB DE CASTILLA"
SHORT, FULL = "A. ANTOLIN ORTIZ", "ALBA ANTOLIN ORTIZ"


@pytest.fixture(scope="module")
def sample():
    return unwrap(json.loads((ROOT / "src" / "JSON_samples" / "feb_game.json").read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def team(sample):
    """The id of the team of ``feb_game``: the one its rosters have to say."""
    return str(sample["BOXSCORE"]["TEAM"][0]["id"])


def joined(games, rosters=(), decisions=()):
    """``{id: the id of the same person that stays}``."""
    return {link["external"]: link["feb"] for link in link_feb(games, rosters, decisions)}


class TestTheSameRecord:
    def test_the_same_full_name_and_birth_under_two_ids_is_one_person_with_the_id_of_the_last_roster(self):
        rosters = [roster(100, FULL, "2003-02-01", season="2022"), roster(200, "Antolín Ortiz, Alba", "2003-02-01", season="2024")]
        assert joined([], rosters) == {"feb:100": "feb:200"}

    def test_the_same_name_with_another_birth_or_the_same_birth_with_another_name_are_two_people(self):
        assert joined([], [roster(100, FULL, "2003-02-01"), roster(200, FULL, "2004-02-01"), roster(300, "ANA ANTOLIN ORTIZ", "2003-02-01")]) == {}

    def test_a_row_without_a_name_or_a_birth_proves_nothing_and_the_seasons_of_one_id_are_one_person(self):
        assert joined([], [roster(100, FULL, "2003-02-01", season="2022"), roster(100, FULL, "2003-02-01", season="2024"), roster(200, FULL, None), roster(300, None, "2003-02-01")]) == {}

    def test_two_ids_of_the_same_record_that_share_a_game_are_two_people(self, sample):
        rosters = [roster(100, FULL, "2003-02-01"), roster(200, FULL, "2003-02-01")]
        assert joined([feb_game(sample, [(100, SHORT, CLUB, "7"), (200, SHORT, CLUB, "8")], collection=SEASON)], rosters) == {}


class TestTheSameTeamAndSeason:
    def test_two_ids_with_the_same_name_and_shirt_that_never_play_together_are_one_person(self, sample):
        """Neither has a record: the last one to play stays."""
        games = [feb_game(sample, [(200, SHORT, CLUB, "7")], collection=SEASON, when="05-10-2024 - 18:00"), feb_game(sample, [(100, SHORT, CLUB, "07")], collection=SEASON, when="12-10-2024 - 18:00")]
        assert joined(games) == {"feb:200": "feb:100"}

    def test_the_id_of_the_box_is_the_one_of_the_roster_that_never_plays_regression(self, sample, team):
        """The box of the team uses an id with no record and its roster has another one for the same player: the bio, the photo and the links were of the second, the games of the first."""
        assert joined([feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON)], [roster(200, FULL, "2003-02-01", season="2024", team=team)]) == {"feb:100": "feb:200"}

    @pytest.mark.parametrize("name, shirt, other_season", [
        (SHORT, "9", False),                       # another shirt in the same season
        ("B. ANTOLIN ORTIZ", "7", False),          # another initial
        ("A. ORTIZ ANTOLIN", "7", False),          # the surnames the other way round
        (SHORT, "7", True),                        # another season: brothers inherit the team and the shirt (one pair in twenty of the archive)
    ])
    def test_what_is_not_the_same_name_shirt_team_and_season_is_not_joined(self, sample, name, shirt, other_season):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON), feb_game(sample, [(200, name, CLUB, shirt)], collection=LATER if other_season else SEASON)]
        assert joined(games) == {}

    @pytest.mark.parametrize("box, full", [
        (SHORT, "ALBA MARIA ANTOLIN ORTIZ"),                   # the initial of the first given name and nothing of the second
        ("A. ANTOLIN", "ALBA MARIA DEL MAR ANTOLIN"),
        ("A. ANTOLIN", FULL),                                  # the second surname is left out
        ("A. ANTOLIN", "ALBA MARIA ANTOLIN ORTIZ"),
    ])
    def test_the_box_leaves_out_words_of_the_full_name_regression(self, sample, team, box, full):
        """#1424: 219 ids of the archive had in their team one person whose compound given name (or second surname) the box does not write, and nothing against it. FEB has retired the 219."""
        games = [feb_game(sample, [(100, box, CLUB, "7")], collection=SEASON)]
        assert joined(games, [roster(200, full, "2003-02-01", season="2024", team=team, shirt="7")]) == {"feb:100": "feb:200"}
        assert joined(games, [roster(200, full, "2003-02-01", season="2024", team=team, shirt="8")]) == {}                         # the same brakes as with the same name

    @pytest.mark.parametrize("box", ["M. ANTOLIN ORTIZ", "A. ORTIZ ANTOLIN", "A. ANTOLIN SANZ", "A. MARIA ORTIZ", "A. MAR"])
    def test_what_the_full_name_does_not_say_in_a_row_after_the_same_initial_is_somebody_else(self, sample, team, box):
        """The initial of another given name never happens in the archive."""
        assert joined([feb_game(sample, [(100, box, CLUB, "7")], collection=SEASON)], [roster(200, "ALBA MARIA ANTOLIN ORTIZ", "2003-02-01", season="2024", team=team, shirt="7")]) == {}

    def test_a_short_name_that_fits_two_people_of_the_team_is_nobody(self, sample, team):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON)]
        rosters = [roster(200, "ALBA MARIA ANTOLIN ORTIZ", "2003-02-01", season="2024", team=team), roster(300, "ANA ANTOLIN ORTIZ", "2005-02-01", season="2024", team=team)]
        assert joined(games, rosters) == {} and joined(games, rosters[:1]) == {"feb:100": "feb:200"} and joined(games, rosters[1:]) == {"feb:100": "feb:300"}

    def test_a_short_name_does_not_make_one_person_of_two_whose_full_names_differ_regression(self, sample, team):
        """Review of #1425: «A. ANTOLIN» may be either of them, and through it the ids of the two were one person: the pairs were looked at and what they join was not."""
        games = [feb_game(sample, [(pid, name, CLUB, "7")], collection=SEASON) for pid, name in ((100, "A. ANTOLIN"), (300, "A. ANTOLIN SANZ"))]
        record = roster(200, FULL, "2003-02-01", season="2024", team=team, shirt="7")
        assert joined(games, [record]) == {} and joined(games[:1], [record]) == {"feb:100": "feb:200"} and joined(games) == {"feb:100": "feb:300"}

    def test_the_names_of_an_id_are_the_ones_of_all_its_seasons(self, sample):
        """The box of one season leaves out what the one of another writes. A name that contradicts the full one is somebody else, and one the person already had is hers: seven ids of the archive, all retired by FEB, have the
        shirt of a person of their team and a slip of her surnames that the boxes of another season have too."""
        def games(mine, *hers):
            return [feb_game(sample, [(100, mine, CLUB, "7")], collection=SEASON), *(feb_game(sample, [(200, name, CLUB, "7")], collection=season) for name, season in zip(hers, (SEASON, LATER)))]
        assert joined(games("A. ANTOLIN SANZ", "A. ANTOLIN", SHORT)) == {} and joined(games("A. ANTOLIN SANZ", "A. ANTOLIN")) == {"feb:100": "feb:200"}
        assert joined(games("A. ANTOLIM ORTIZ", SHORT, "A. ANTOLIM ORTIZ")) == {"feb:100": "feb:200"} and joined(games("A. ANTOLIM ORTIZ", SHORT)) == {}

    @pytest.mark.parametrize("one, other", [("A. ANTOLIN", "A. ORTIZ"), ("A. ANTOLIN", SHORT)])
    def test_the_short_names_of_one_full_name_are_one_person(self, sample, team, one, other):
        """Real case: the boxes write her first surname under an id and the second under another one. They do not fit each other, and both are in the name of the roster."""
        games = [feb_game(sample, [(pid, name, CLUB, "7")], collection=SEASON) for pid, name in ((100, one), (300, other))]
        assert joined(games, [roster(200, "ALBA MARIA ANTOLIN ORTIZ", "2003-02-01", season="2024", team=team, shirt="7")]) == {"feb:100": "feb:200", "feb:300": "feb:200"}

    def test_a_person_whose_records_write_her_name_in_two_orders_is_still_one(self, sample, team):
        """Real case: the full name and the birth joined the two records, and the id of the boxes only fits one of the two orders."""
        rosters = [roster(200, "ANTOLIN ALBA", "2003-02-01", season="2023"), roster(300, "ALBA ANTOLIN", "2003-02-01", season="2024", team=team)]
        assert joined([feb_game(sample, [(100, "A. ANTOLIN", CLUB, "7")], collection=SEASON)], rosters) == {"feb:100": "feb:300", "feb:200": "feb:300"}

    def test_the_same_shirt_in_one_squad_is_worth_more_than_another_one_in_a_second_squad(self, sample, team):
        """Real case (review of #1415): the boxes and the rosters of two squads of a player use an id each, with the same shirt in one and the next number in the other. Four more pairs of the archive have the two answers,
        and they are brothers who played together."""
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON), feb_game(sample, [(100, SHORT, CLUB, "9")], collection=LATER)]
        assert joined(games, [roster(200, FULL, "2003-02-01", season="2024", team=team, shirt="7"), roster(200, FULL, "2003-02-01", season="2025", team=team, shirt="8")]) == {"feb:100": "feb:200"}

    def test_an_id_with_no_shirt_does_not_join_two_that_wear_different_ones(self, sample):
        """Review of #1415: each of the two could be the one with no shirt, but not both, and nothing says which."""
        games = [feb_game(sample, [(pid, SHORT, CLUB, shirt)], collection=SEASON) for pid, shirt in ((100, "7"), (200, "9"), (300, ""))]
        assert joined(games) == {} and joined([games[0], games[2]]) == {"feb:100": "feb:300"}

    def test_two_ids_that_share_a_game_are_two_people(self, sample):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7"), (200, SHORT, CLUB, "8")], collection=SEASON), feb_game(sample, [(200, SHORT, CLUB, "7")], collection=SEASON)]
        assert joined(games) == {}

    def test_two_ids_with_a_record_of_their_own_are_two_people(self, sample, team):
        """Two sisters of the same team with the same initial who never played the same day: both have their birth in the rosters."""
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON), feb_game(sample, [(200, SHORT, CLUB, "7")], collection=SEASON)]
        assert joined(games, [roster(100, FULL, "2003-02-01", season="2024", team=team), roster(200, "ANA ANTOLIN ORTIZ", "2005-02-01", season="2024", team=team)]) == {}

    def test_an_id_that_could_be_either_of_two_people_is_nobody(self, sample, team):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON)]
        rosters = [roster(200, FULL, "2003-02-01", season="2024", team=team), roster(300, "ANA ANTOLIN ORTIZ", "2005-02-01", season="2024", team=team)]
        assert joined(games, rosters) == {}

    def test_the_season_is_the_one_of_the_collection(self, sample, team):
        """The championship of 2020/21 was played in September of 2021 and its games say ``_season`` 2021: its rosters are the ones of 2020."""
        game = {**feb_game(sample, [(100, SHORT, CLUB, "7")], collection="CE_SSAA_Cadete_Fem_2020_2021_EF3A-3B_EF3A-3B"), "_season": "2021"}
        assert joined([game], [roster(200, FULL, "2005-02-01", season="2020", team=team, shirt="7")]) == {"feb:100": "feb:200"}


class TestAPersonWithMoreIds:
    def test_the_two_proofs_together_join_three_ids_into_the_one_of_the_last_roster(self, sample, team):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON)]
        rosters = [roster(300, FULL, "2003-02-01", season="2024", team=team), roster(200, FULL, "2003-02-01", season="2025")]
        assert joined(games, rosters) == {"feb:100": "feb:200", "feb:300": "feb:200"}

    def test_a_link_says_the_proof_the_name_and_the_teams_where_the_id_was(self, sample, team):
        """The rows of the person are all under the id that stays: the teams are only here, and they tell the staff what each id brought (#1413)."""
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=season) for season in (LATER, SEASON, SEASON)]
        rosters = [roster(300, FULL, "2003-02-01", season="2024", team=team), roster(200, FULL, "2003-02-01", season="2025")]
        link = {"status": "linked", "feb": "feb:200"}
        assert link_feb(games, rosters) == [
            {**link, "external": "feb:100", "method": "name+team", "name": SHORT, "teams": [["2024", team], ["2025", team]]},
            {**link, "external": "feb:300", "method": "name+birth", "name": FULL, "teams": [["2024", team]]}]

    def test_the_answer_does_not_depend_on_the_order(self, sample, team):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7")], collection=SEASON, when="05-10-2024 - 18:00"), feb_game(sample, [(400, SHORT, CLUB, "7")], collection=SEASON, when="05-10-2024 - 18:00")]
        rosters = [roster(300, FULL, "2003-02-01", season="2024", team=team), roster(200, FULL, "2003-02-01", season="2024")]
        answers = [link_feb(g, r) for g in itertools.permutations(games) for r in itertools.permutations(rosters)]
        assert all(answer == answers[0] for answer in answers) and len(answers[0]) == 3


class TestTheDecisionsOfTheStaff:
    """``decisions/links.json`` with the source ``feb``: the pair has no order, ``rejected`` says they are two people and ``linked`` that they are one."""

    def decision(self, one, other, status):
        return {"source": "feb", "external": f"feb:{one}", "feb": f"feb:{other}", "status": status, "reason": "revisado", "by": "staff"}

    def test_two_ids_the_staff_says_are_two_people_are_not_joined_by_any_proof(self):
        rosters = [roster(100, FULL, "2003-02-01", season="2022"), roster(200, FULL, "2003-02-01", season="2024")]
        assert joined([], rosters, [self.decision(200, 100, "rejected")]) == {}

    def test_two_ids_the_staff_says_are_one_person_are_joined_without_proof_and_even_if_they_share_a_game(self, sample):
        games = [feb_game(sample, [(100, SHORT, CLUB, "7"), (200, "A. ANTOLIN", CLUB, "8")], collection=SEASON)]
        [link] = link_feb(games, [], [self.decision(100, 200, "linked")])
        assert (link["external"], link["feb"], link["method"]) == ("feb:100", "feb:200", "staff")

    def test_decisions_that_contradict_each_other_through_a_third_id_join_nobody(self):
        """Review of #1415: 100 is 200 and 200 is 300, but 100 is not 300: one of the three is wrong and nothing says which."""
        rosters = [roster(pid, f"{FULL} {pid}", None) for pid in (100, 200, 300)]
        said = [self.decision(100, 200, "linked"), self.decision(200, 300, "linked")]
        assert joined([], rosters, said) == {"feb:100": "feb:300", "feb:200": "feb:300"} and joined([], rosters, [*said, self.decision(300, 100, "rejected")]) == {}

    def test_an_id_that_is_not_the_person_leaves_her_other_ids_together_regression(self):
        """#1413: her profile has the three and the staff says of one that it is somebody else. The decision knows the other ids she had (``aliases``) and it used to split the three of them."""
        rosters = [roster(pid, FULL, "2003-02-01", season=season) for pid, season in ((100, "2022"), (200, "2023"), (300, "2024"))]
        assert joined([], rosters) == {"feb:100": "feb:300", "feb:200": "feb:300"}
        assert joined([], rosters, [{**self.decision(200, 300, "rejected"), "aliases": ["feb:100"]}]) == {"feb:100": "feb:300"}
        assert joined([], rosters, [self.decision(200, 300, "rejected")]) == {}                     # without them nothing says which of the two is the third

    @pytest.fixture()
    def through_another(self, sample):
        """``(games, decision)``: 100 and 300 are one person only through 200, who is in the team of the first in one season and in the one of the second in the next. The staff, on the profile of the person (300),
        says that 200 is somebody else. In the archive of 28/12/2026 it was so with 3 of the 45 other ids of the persons with three or more."""
        games = [feb_game(sample, [(pid, SHORT, CLUB, "7")], collection=season) for pid, season in ((100, SEASON), (200, SEASON), (200, LATER), (300, LATER))]
        return games, {**self.decision(200, 300, "rejected"), "aliases": ["feb:100"]}

    def test_the_id_that_joined_two_others_takes_neither_with_it_regression(self, through_another):
        """Review of #1419: without 200 no proof was left between 100 and 300, and the seasons of 100 left the profile although nobody had said a word about them."""
        games, out = through_another
        assert joined(games) == {"feb:100": "feb:300", "feb:200": "feb:300"}
        [link] = link_feb(games, [], [out])
        assert (link["external"], link["feb"], link["method"]) == ("feb:100", "feb:300", "kept")

    def test_what_the_person_kept_is_worth_less_than_whatever_says_that_they_are_two(self, sample, team, through_another):
        games, out = through_another
        records = [roster(100, FULL, "2003-02-01", season="2024", team=team), roster(300, "ANA ANTOLIN ORTIZ", "2005-02-01", season="2025", team=team)]
        assert joined([*games, feb_game(sample, [(100, SHORT, CLUB, "7"), (300, SHORT, CLUB, "8")], collection="LF_ENDESA_2026_2027_LIGA_REGULAR")], [], [out]) == {}          # a game together
        assert joined(games, records, [out]) == {}                                                    # a record each
        assert joined(games, [], [out, self.decision(100, 300, "rejected")]) == {}                    # the staff, later

    def test_an_id_the_person_had_and_is_no_longer_in_the_data_is_nobody(self, through_another):
        games, out = through_another
        assert joined(games, [], [{**out, "aliases": ["feb:100", "feb:999"]}]) == {"feb:100": "feb:300"}

    def test_a_decision_on_an_id_that_is_not_in_the_data_joins_nobody(self, sample):
        assert joined([feb_game(sample, [(100, SHORT, CLUB)], collection=SEASON)], [], [self.decision(100, 999, "linked")]) == {}
