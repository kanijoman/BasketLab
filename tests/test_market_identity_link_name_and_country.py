"""The link by the date of birth when the name is not written the same way (#1409): with ONE word in common the country and the rest of the name decide, and who has the name but not the date may have a slip in it.

Each kind of match was counted on the real players of FIBA and again with every date moved (docs/evaluaciones/2026-12-24_identidades.md): the surname, the country and a form of the given name are the same person; the
given name alone with another country comes out just as often with the wrong dates. The names are made up; the way they differ is the one of the real cases.
"""
import pytest

from src.market.identity_link import external_players, link_players

BIRTH = "2004-05-06"


def person(pid, name, country="ESPAÑA", birth=BIRTH):
    """A row of the FEB rosters."""
    return {"person_id": f"feb:{pid}", "name": name, "birth": birth, "season": "2025", "team_id": "1", "nationality": country}


def player(name, country="ESP", birth=BIRTH, **over):
    """A player of FIBA as ``external_players`` gives him."""
    return {"id": "fiba:1", "name": name, "birth": birth, "nationalities": [country], **over}


def link(someone, *persons):
    found = link_players(persons, [someone])
    return found[0] if found else None


def candidates(found):
    return [(c["feb"], c["reason"]) for c in found["candidates"]]


@pytest.mark.parametrize("fiba, code, feb, country, shared", [
    ("Vlad Petrenko", "UKR", "VLADYSLAV PETRENKO", "UCRANIA", ["PETRENKO"]),                          # a short form of the given name
    ("Andjela Kovac", "BIH", "ANDELA KOVAC HADZIC", "BOSNIA-HERZERGOVINA", ["KOVAC"]),                # a letter less, and a country FEB writes its own way
    ("Lukas Muller", "GER", "LUKAS ENGELHARDT MUELLER", "ALEMANIA", ["LUKAS"]),                       # the surname in another spelling
])
def test_one_word_the_country_and_the_rest_of_the_name_alike_link_regression(fiba, code, feb, country, shared):
    found = link(player(fiba, code), person(1, feb, country))
    assert (found["status"], found["feb"], found["shared"]) == ("linked", "feb:1", shared)


@pytest.mark.parametrize("fiba, code, feb, country", [
    ("Maite Soler", "ESP", "MARIA TERESA SOLER PONS", "ESPAÑA"),          # only the initial of the given name agrees: a familiar form or a twin
    ("Ana Soler", "ESP", "PAULA SOLER PONS", "ESPAÑA"),
    ("Ana Soler", "ESP", "DIANA SOLER PONS", "ESPAÑA"),                   # a short form is how a name starts, not what it has inside (review of #1415)
    ("M. Soler", "ESP", "M. SOLER PONS", "ESPAÑA"),                       # the same initial on both sides is still an initial (the same review)
    ("Ana S.", "ESP", "ANA S. PONS", "ESPAÑA"),
    ("Lukas Muller", "GER", "LUKAS SCHREIBER", "ALEMANIA"),
    ("Soler Vidal", "ESP", "ANA SOLER PONS", "ESPAÑA"),                   # a given name on one side and a surname on the other
    ("Vlad Petrenko", "UKR", "VLADYSLAV PETRENKO", "POLONIA"),            # another passport: the whole name says it is him
    ("Tristan Vukovic", "SRB", "TRISTAN LARS-VOUKOVITS", "SUECIA"),       # and here the surname only resembles
    ("Lukas Muller", "GER", "LUKAS SCHREIBER", None),                       # a country nobody says rules nobody out
    ("Lukas Muller", "GER", "LUKAS SCHREIBER", "UN PAÍS QUE LA TABLA NO CONOCE"),
])
def test_one_word_with_something_missing_is_for_the_staff(fiba, code, feb, country):
    found = link(player(fiba, code), person(1, feb, country))
    assert found["status"] == "review" and candidates(found) == [("feb:1", "one_word")]


@pytest.mark.parametrize("fiba, code, feb, country", [
    ("Lukas Muller", "GER", "LUKAS GARCIA PONS", "ESPAÑA"),
    ("Paula Johnson", "SWE", "OLIVER QUENTIN JOHNSON", "ESTADOS UNIDOS"),
    ("Maria Burska", "POL", "JESUS MARIA GARCIA PONS", "ESPAÑA"),
    ("Maria-Carmen Danu", "ROU", "CARLA DEL CARMEN SOLER PONS", "ESPAÑA"),          # «Maria» and «Carla» resemble as words and are two names
])
def test_one_word_and_another_country_is_a_coincidence_regression(fiba, code, feb, country):
    """They were ten of the twenty-six players of the queue, and as many come out with the dates moved: each one cost the staff a decision."""
    assert link(player(fiba, code), person(1, feb, country)) is None


def test_a_player_of_two_countries_is_of_both():
    assert link(player("Vlad Petrenko", nationalities=["POL", "UKR"]), person(1, "VLADYSLAV PETRENKO", "UCRANIA"))["status"] == "linked"


class TestTwins:
    """Two persons with the surnames and the date of birth in common. The rosters of FEB have 160 pairs, 21 with the same initial."""

    def test_a_twin_with_the_same_initial_goes_to_review_regression(self):
        """#1126 compared the initials: FIBA's «Marta» was linked to FEB's «MONICA», her sister."""
        found = link(player("Marta Soler Pons"), person(1, "MONICA SOLER PONS"))
        assert found["status"] == "review" and candidates(found) == [("feb:1", "given_name")]

    def test_a_name_inside_the_name_of_the_twin_is_another_name(self):
        """Review of #1415: «Ana» is not a form of «DIANA» as «Vlad» is one of «VLADYSLAV»."""
        found = link(player("Ana Soler Pons"), person(1, "DIANA SOLER PONS"))
        assert found["status"] == "review" and candidates(found) == [("feb:1", "given_name")]
        assert link(player("Vlad Soler Pons"), person(1, "VLADYSLAV SOLER PONS"))["status"] == "linked"

    def test_the_one_with_the_given_name_of_the_player_is_linked(self):
        assert link(player("Marta Soler Pons"), person(1, "MONICA SOLER PONS"), person(2, "MARTA SOLER PONS"))["feb"] == "feb:2"

    def test_the_whole_name_wins_over_a_part_of_it(self):
        """«Maria» is also a part of «MARIANA», the twin."""
        assert link(player("Maria Soler"), person(1, "MARIANA SOLER PONS"), person(2, "MARIA SOLER PONS"))["feb"] == "feb:2"

    def test_two_with_one_word_that_fit_go_to_review(self):
        found = link(player("Vlad Petrenko", "UKR"), person(1, "VLADYSLAV PETRENKO", "UCRANIA"), person(2, "VLADIMIR PETRENKO", "UCRANIA"))
        assert found["status"] == "review" and [c["feb"] for c in found["candidates"]] == ["feb:1", "feb:2"]


class TestTheOthersThatFit:
    """#1418: a link says the other persons the rule saw. Whoever rejects it leaves the player with them, not with nobody."""

    def test_a_link_keeps_the_others_and_what_each_one_lacks_regression(self):
        found = link(player("Marta Soler Pons"), person(1, "MARTA GIL ROS"), person(2, "MARTA SOLER PONS"), person(3, "MONICA SOLER PONS"), person(4, "NEREA GIL ROS"))
        assert (found["status"], found["feb"]) == ("linked", "feb:2")
        assert candidates(found) == [("feb:3", "given_name"), ("feb:1", "one_word")]                  # as in a review: the most words in common first, and only the date is nobody

    def test_who_was_enough_on_his_own_is_kept_too(self):
        found = link(player("Maria Soler"), person(1, "MARIANA SOLER PONS"), person(2, "MARIA SOLER PONS"))
        assert found["feb"] == "feb:2" and found["candidates"] == [{"feb": "feb:1", "shared": ["SOLER"]}]

    def test_they_are_as_many_as_in_a_review(self):
        others = [person(i, "MARTA GIL ROS") for i in range(1, 8)]
        kept, waiting = link(player("Marta Soler Pons"), person(9, "MARTA SOLER PONS"), *others), link(player("Marta Soler Pons"), *others)
        assert (kept["status"], waiting["status"]) == ("linked", "review") and kept["candidates"] == waiting["candidates"] and len(kept["candidates"]) == 5

    def test_with_nobody_else_the_link_says_nothing_of_others(self):
        assert "candidates" not in link(player("Marta Soler Pons"), person(1, "MARTA SOLER PONS"))


class TestADateWithASlip:
    """Four players of FIBA have in FEB their name, their country and a date that differs in one figure: they came out nowhere."""

    @pytest.mark.parametrize("birth", ["2004-05-16", "2004-08-06", "2003-05-06", "2004-06-05"])       # the day, the month, the year, or the day and the month the other way round
    def test_the_name_and_the_country_with_a_slip_in_the_date_go_to_the_queue_never_linked(self, birth):
        found = link(player("Marta Soler"), person(1, "MARTA SOLER PONS", birth=birth))
        assert (found["status"], found["feb"], found["birth"]) == ("review", None, BIRTH) and candidates(found) == [("feb:1", "birth")]

    @pytest.mark.parametrize("name, country, birth", [
        ("MARTA SOLER PONS", "ESPAÑA", "2003-08-06"),             # two parts of the date
        ("MARTA SOLER PONS", "FRANCIA", "2004-05-16"),            # another country
        ("MARTA SOLER PONS", None, "2004-05-16"),                 # an unknown one: a namesake is not evidence
        ("MONICA SOLER PONS", "ESPAÑA", "2004-05-16"),            # one word
    ])
    def test_a_namesake_is_not_a_slip(self, name, country, birth):
        assert link(player("Marta Soler"), person(1, name, country, birth)) is None

    def test_another_given_name_with_both_surnames_is_not_a_slip(self):
        assert link(player("Marta Soler Pons"), person(1, "MONICA SOLER PONS", birth="2004-05-16")) is None

    def test_who_has_the_exact_date_is_linked_and_the_other_is_not_proposed(self):
        found = link(player("Marta Soler"), person(1, "MARTA SOLER VIDAL", birth="2004-05-16"), person(2, "MARTA SOLER PONS"))
        assert (found["status"], found["feb"]) == ("linked", "feb:2")

    def test_a_date_corrected_in_a_later_roster_is_the_exact_one(self):
        assert link(player("Marta Soler"), person(1, "MARTA SOLER PONS", birth="2004-05-16"), person(1, "MARTA SOLER PONS"))["status"] == "linked"


def test_the_answer_does_not_depend_on_the_order():
    rows = [person(1, "VLADYSLAV PETRENKO", "UCRANIA"), person(2, "MARTA SOLER PONS", birth="2004-05-16"), person(3, "MONICA SOLER PONS"), person(4, "LUKAS SCHREIBER", "ALEMANIA"), person(4, "LUKAS SCHREIBER", None)]
    everybody = [player("Vlad Petrenko", "UKR", id="fiba:1"), player("Marta Soler", id="fiba:2"), player("Marta Soler Pons", id="fiba:3"), player("Lukas Muller", "GER", id="fiba:4")]
    found = link_players(rows, everybody)
    assert [l["status"] for l in found] == ["linked", "review", "review", "review"] and found == link_players(rows[::-1], everybody[::-1])


def test_a_player_has_the_countries_of_all_his_games():
    def game(country):
        return {"BOXSCORE": {"TEAM": [{"PLAYER": [{"id": "fiba:1", "name": "Vlad Petrenko", "birth": BIRTH, "min": "10", "nationality": country}]}]}}

    for games in (["UKR", "POL", "UKR", None], [None, "POL", "UKR"]):
        assert external_players(map(game, games))[0]["nationalities"] == ["POL", "UKR"]
