"""What everybody says when two names agree (#1408), for the players of FBCYL, who have no date of birth: two clubs go together when they already share persons (a federation writes a club with its sponsor, or the club
that another one feeds), and a pair of surnames that is unique is no proof when both are so common that a stranger would have them.

The players are the ones of the REAL game of the fixture; the persons of FEB, the ones of the real sample game with the names written the way FEB writes them.
"""
import copy

import pytest

from market_helpers import feb_game, feb_name, roster
from test_market_identity_link_fbcyl import COMPETITIONS, cadete, doc, link_among, named, players, sample  # noqa: F401  (the fixtures of the rule of FBCYL)

from src.market.feb_persons import feb_persons
from src.market.identity_link_fbcyl import link_fbcyl

SPONSOR = "PATROCINADOR NUEVO"


class TestClubsThatGoTogether:
    """The three play in the same club of FBCYL and, in FEB, in a team with the name of a sponsor, which has no word in common with it."""

    @pytest.fixture()
    def team(self, doc):  # noqa: F811
        young = cadete(doc)
        return [p for p in young if p["clubs"] == young[0]["clubs"]][:3]

    def persons(self, sample, team, known, brothers=(0, 1, 2)):  # noqa: F811
        """FEB: the team of the sponsor, a brother of ``brothers`` in a men's team (the surnames of the two are not unique) and a roster with the full name and the birth of ``known``."""
        family = [(200 + i, f"X. {' '.join(team[i]['name'].split()[1:])}", "OTRO CLUB") for i in brothers]
        games = [feb_game(sample, [(100 + i, feb_name(p), SPONSOR) for i, p in enumerate(team)]), feb_game(sample, family, competition="PRIMERA FEB")]
        return feb_persons(games, rosters=[roster(100 + i, team[i]["name"], "2011-09-09") for i in known], competitions=COMPETITIONS)

    def test_two_persons_in_common_corroborate_another_player_of_the_two_clubs(self, sample, team):  # noqa: F811
        link = link_among(self.persons(sample, team, known=(0, 1)), team, team[2])
        assert (link["status"], link["feb"], link["method"], link["shared"]) == ("linked", "feb:102", "name+partner", [team[2]["clubs"][0], SPONSOR])

    def test_one_person_in_common_is_a_coincidence(self, sample, team):  # noqa: F811
        """Measured with the full names: 2 of 31 were another person with one in common, and none of 266 with two or more."""
        assert link_among(self.persons(sample, team, known=(0,)), team, team[2])["status"] == "review"

    @pytest.mark.parametrize("clubs, status", [(("C.D. LEON", "BALONCESTO LEON", "C.D. LEON"), "review"), (("C.B. LEON", "BALONCESTO LEON", "CB LEON"), "linked")])
    def test_the_persons_of_a_club_of_another_kind_are_not_in_common(self, sample, team, clubs, status):  # noqa: F811
        """Review of #1415: ``C.D. LEON`` and ``BALONCESTO LEON`` are two clubs, as for the proof of the club (#1127); ``C.B.`` and ``BALONCESTO`` are the same kind."""
        team = [{**p, "clubs": [club]} for p, club in zip(team, clubs)]
        assert link_among(self.persons(sample, team, known=(0, 1)), team, team[2])["status"] == status

    def test_the_player_is_not_one_of_the_persons_in_common(self, sample, team):  # noqa: F811
        """Her unique surnames link her before anybody looks at the clubs: she cannot be the second person that proves it is her."""
        link = link_among(self.persons(sample, team, known=(0,), brothers=(0, 1)), team, team[2])
        assert (link["status"], link["method"]) == ("linked", "name+unique")

    def test_a_person_with_two_ids_in_fbcyl_is_one_in_common(self, sample, team):  # noqa: F811
        """Real case: FBCYL has the same player twice, with another ``uuid``."""
        again = {**team[0], "id": "fbcyl:otra-vez", "uuid": "otra-vez"}
        persons, everybody = self.persons(sample, team, known=(0,)), [*team, again]
        assert link_among(persons, everybody, again)["feb"] == link_among(persons, everybody, team[0])["feb"] == "feb:100"
        assert link_among(persons, everybody, team[2])["status"] == "review"

    def test_the_answer_does_not_depend_on_the_order(self, sample, team):  # noqa: F811
        persons = self.persons(sample, team, known=(0, 1))
        assert link_fbcyl(persons, team) == link_fbcyl(dict(reversed(persons.items())), team[::-1])


class TestCommonSurnames:
    """#1327 links the only pair of surnames of FEB and FBCYL. With two very common surnames the only pair may be of two persons: as many as
    shuffled names find (#1408)."""

    def persons(self, sample, *common, club="CLUB DISTINTO DEL TODO"):  # noqa: F811
        """FEB: ``A. ANTOLIN ORTIZ`` and, for each of the ``common`` surnames, twenty persons with the same initial that have it and another surname."""
        crowd = [(1000 * n + i, f"A. {surname} APELLIDO{chr(65 + i)}", "OTRO CLUB") for n, surname in enumerate(common, 1) for i in range(20)]
        return feb_persons([feb_game(sample, [(100, "A. ANTOLIN ORTIZ", club)]), feb_game(sample, crowd)], competitions=COMPETITIONS)

    def test_a_unique_pair_of_two_common_surnames_is_no_proof_regression(self, sample, players):  # noqa: F811
        link = link_among(self.persons(sample, "ANTOLIN", "ORTIZ"), players, named(players, "A ANTOLIN ORTIZ"))
        assert link["status"] == "review" and [c["feb"] for c in link["candidates"]] == ["feb:100"]

    @pytest.mark.parametrize("common", [("ANTOLIN", "OTRO"), ("OTRO", "ORTIZ"), ("OTRO", "MAS")])
    def test_one_rare_surname_is_enough(self, sample, players, common):  # noqa: F811
        link = link_among(self.persons(sample, *common), players, named(players, "A ANTOLIN ORTIZ"))
        assert (link["status"], link["method"]) == ("linked", "name+unique")

    def test_the_club_still_corroborates_a_player_with_common_surnames(self, sample, players):  # noqa: F811
        player = named(players, "A ANTOLIN ORTIZ")
        link = link_among(self.persons(sample, "ANTOLIN", "ORTIZ", club=player["clubs"][0]), players, player)
        assert (link["status"], link["method"]) == ("linked", "name+club")


def test_the_inputs_are_not_changed(sample, players):  # noqa: F811
    persons = feb_persons([feb_game(sample, [(100 + i, feb_name(p), SPONSOR) for i, p in enumerate(players[:4])])], competitions=COMPETITIONS)
    before = copy.deepcopy((persons, players))
    link_fbcyl(persons, players)
    assert (persons, players) == before
