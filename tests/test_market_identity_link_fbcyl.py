"""The link of the players of FBCYL to the person of FEB (#978, sub-issue of #885): FBCYL has no date of birth, so the name key (initial + surnames, in their order) finds the candidates and something else corroborates.

Measured on the whole archive (docs/evaluaciones/2026-11-18_enlace-fiba-feb.md): a player of FBCYL is its ``uuid`` (the ``actorId`` is a new one in every game: 11,614 of them for 2,253 persons), the
candidates of the other sex or too old for the category of the player are not the same person, and a candidate is linked only when its club corroborates it or when its full name (the FEB rosters have it,
with the date of birth) is the same and its birth fits the category. Everything else with a candidate goes to ``review``.

The FBCYL side is the REAL game of the fixture (Primera Nacional Femenina, 2026/27); the FEB side is the real sample game of FEB with the players written the way FEB writes them (``X. SURNAME1 SURNAME2``) and
the roster rows the way the roster sweep writes them; gender and category come from the real catalogue.
"""
import copy
import gzip
import json
from pathlib import Path

import pytest

from market_helpers import feb_game, feb_name, roster, unwrap

from src.market.feb_persons import feb_competitions, feb_persons
from src.market.identity_link_fbcyl import fbcyl_age_groups, fbcyl_players, link_fbcyl
from src.market.link_ages import age_fits
from src.market.link_clubs import club_words
from src.market.link_names import another_given_name, name_key
from src.services.competition_catalogue import DEFAULT_CATALOGUE

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = json.loads((ROOT / DEFAULT_CATALOGUE).read_text(encoding="utf-8"))["competitions"]
AGES = fbcyl_age_groups(CATALOGUE)
COMPETITIONS = feb_competitions(CATALOGUE)
CADETE = next(e["fbcyl"]["competition_id"] for e in CATALOGUE if e.get("league") == "fbcyl" and e.get("age_group") == "U16")


@pytest.fixture(scope="module")
def doc():
    return unwrap(json.loads(gzip.decompress((ROOT / "tests" / "fixtures" / "fbcyl_game_ok.json.gz").read_bytes())))


@pytest.fixture(scope="module")
def players(doc):
    return fbcyl_players([doc], AGES)


@pytest.fixture(scope="module")
def sample():
    return unwrap(json.loads((ROOT / "src" / "JSON_samples" / "feb_game.json").read_text(encoding="utf-8")))


def cadete(doc):
    """The players of the same real game as if it were a cadete (U16) one of the catalogue, those written with their full name first (the rosters of FEB have the full name)."""
    young = copy.deepcopy(doc)
    young["_competition"] = CADETE
    return full_form(fbcyl_players([young], AGES))


def full_form(players):
    return sorted(players, key=lambda p: (len(p["name"].split()[0]) == 1, p["id"]))


def link_of(persons, player):
    links = link_fbcyl(persons, [player])
    return links[0] if links else None


def named(players, name):
    return next(p for p in players if p["name"] == name)


def link_among(persons, players, player):
    """The link of ``player`` when every player of the archive is linked at once (the uniqueness of a surname pair is counted over all of them)."""
    return next((l for l in link_fbcyl(persons, players) if l["external"] == player["id"]), None)


class TestFbcylPersons:
    def test_a_player_is_its_uuid_not_the_actor_id_of_each_game(self, doc, players):
        """Real data: FBCYL gives the same person a new ``actorId`` in every game; the ``uuid`` stays."""
        other = copy.deepcopy(doc)
        for team in other["stats"]["teams"]:
            for player in team["players"]:
                player["actorId"] += 100000
        both = fbcyl_players([doc, other], AGES)
        assert len(both) == len(players) >= 18 and all(p["id"] == f"fbcyl:{p['uuid']}" for p in both)

    def test_the_clubs_of_every_game_are_kept(self, doc):
        other = copy.deepcopy(doc)
        other["stats"]["teams"][0]["name"] = "OTRO CLUB DE LA MISMA JUGADORA"
        uuid = doc["stats"]["teams"][0]["players"][0]["uuid"]
        person = next(p for p in fbcyl_players([doc, other], AGES) if p["uuid"] == uuid)
        assert person["clubs"] == sorted({doc["stats"]["teams"][0]["name"], "OTRO CLUB DE LA MISMA JUGADORA"})

    def test_sex_category_and_season_come_from_the_game_and_the_catalogue(self, players):
        assert {(tuple(p["genders"]), tuple(p["age_groups"]), tuple(p["seasons"])) for p in players} == {(("F",), ("senior",), (2026,))}   # Primera Nacional Femenina

    def test_a_player_without_uuid_is_left_out(self, doc, players):
        bare = copy.deepcopy(doc)
        bare["stats"]["teams"][0]["players"][0]["uuid"] = None
        assert len(fbcyl_players([bare], AGES)) == len(players) - 1


class TestNameKey:
    @pytest.mark.parametrize("a,b", [("V. IBAÑEZ BARREIRO", "VIRGINIA IBAÑEZ BARREIRO"), ("G MURCIANO SAMPERIO", "G. Murciano Samperio"), ("M. DE LA TORRE PEREZ", "MARIA DE LA TORRE PEREZ")])
    def test_the_initial_form_and_the_full_form_of_the_same_player_have_the_same_key(self, a, b):
        assert name_key(a) == name_key(b)

    def test_another_initial_other_surnames_or_the_surnames_the_other_way_round_is_another_key(self):
        """Real case: ``ALBA LÓPEZ HERNÁNDEZ`` (FBCYL) is not ``A. HERNANDEZ LOPEZ`` (FEB): both leagues write the surnames in the same order."""
        assert len({name_key("V. IBAÑEZ BARREIRO"), name_key("B. IBAÑEZ BARREIRO"), name_key("V. IBAÑEZ MARTINEZ"), name_key("V. BARREIRO IBAÑEZ")}) == 4

    def test_a_name_with_a_single_word_has_no_key(self):
        assert name_key("PAULA") is None and name_key("") is None

    @pytest.mark.parametrize("marked", ["(REF) NOA GARRIDO RODRÍGUEZ", "(Re) NOA GARRIDO RODRÍGUEZ", "(JUN) NOA GARRIDO RODRÍGUEZ"])
    def test_the_marks_of_fbcyl_before_the_name_are_not_part_of_it(self, marked):
        """Real data: FBCYL writes ``(REF)`` (a player who reinforces the team) or ``(JUN)`` before the name of 109 player-games; with the mark the key was ``(``."""
        assert name_key(marked) == name_key("N. GARRIDO RODRIGUEZ")


class TestClub:
    def test_club_words_ignore_particles_initials_and_the_words_every_club_has(self):
        assert club_words("C.D.ART-CHIVO OVIEDO SAT LOGISTICA") == {"ART", "CHIVO", "OVIEDO", "SAT", "LOGISTICA"} and club_words("CB DE LA VILLA") == {"VILLA"}
        assert club_words("BALONCESTO LA FLECHA") == {"FLECHA"} and club_words("CLUB BALONCESTO ESCUELA") == set()
        assert club_words('C.B. PUMARIN "A"') == {"PUMARIN"}                    # real FBCYL team: the quotes and the letter of the team are not the club

    def test_the_same_key_in_a_club_with_the_same_words_is_linked(self, sample, players):
        player = players[0]
        link = link_of(feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], competitions=COMPETITIONS), player)
        assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:100", "name+club") and len(link["shared"]) >= 2

    def test_the_same_short_club_name_corroborates(self, sample, players):
        """Real case: ``BALONCESTO LA FLECHA`` in both leagues has a single word that is not generic, and it is the same club."""
        player = {**players[0], "clubs": ["BALONCESTO LA FLECHA"]}
        link = link_of(feb_persons([feb_game(sample, [(100, feb_name(player), "BALONCESTO LA FLECHA")])], competitions=COMPETITIONS), player)
        assert link["status"] == "linked" and link["shared"] == ["FLECHA"]

    def test_two_clubs_that_share_only_generic_words_do_not_corroborate(self, sample, players):
        player = {**players[0], "clubs": ["BALONCESTO LA FLECHA"]}
        link = link_of(feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB BALONCESTO OTRO")])], competitions=COMPETITIONS), player)
        assert link["method"] != "name+club"                              # the generic words are no proof of the club; what links her (she is alone in the list) is her unique pair of surnames (#1327)

    def test_a_person_in_two_clubs_is_corroborated_by_either(self, sample, players):
        player = players[0]
        games = [feb_game(sample, [(100, feb_name(player), "OTRO CLUB DISTINTO")]), feb_game(sample, [(100, feb_name(player), player["clubs"][0])])]
        assert link_of(feb_persons(games, competitions=COMPETITIONS), player)["status"] == "linked"


class TestWhoCanBeTheSamePerson:
    def test_a_candidate_of_the_other_sex_is_not_a_candidate(self, sample, players):
        """Real case: ``ALVARO MARTIN PEREZ`` (FBCYL, men) and ``A. MARTÍN PÉREZ`` (FEB, women's leagues). Not even a review."""
        player = players[0]                                                  # a woman (Primera Nacional Femenina)
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])], competition="PRIMERA FEB")], competitions=COMPETITIONS)
        assert link_of(persons, player) is None

    def test_a_candidate_too_old_for_the_category_is_not_a_candidate(self, doc, sample):
        """Real case: ``ANGELA PEREZ ALONSO`` (FBCYL cadete) and ``A. PEREZ ALONSO`` born in 1993."""
        player = cadete(doc)[0]
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], rosters=[roster(100, player["name"], "1993-05-01")], competitions=COMPETITIONS)
        assert link_of(persons, player) is None

    def test_two_sisters_of_the_same_club_are_told_apart_by_the_birth(self, doc, sample):
        """The risk of the club rule: two sisters with the same initial in the same club. Only the one whose birth fits a cadete of 2026/27 can be her."""
        player = cadete(doc)[0]
        game = feb_game(sample, [(100, feb_name(player), player["clubs"][0]), (101, feb_name(player), player["clubs"][0])])
        persons = feb_persons([game], rosters=[roster(100, player["name"] + " MAYOR", "2006-02-01"), roster(101, player["name"], "2011-09-09")], competitions=COMPETITIONS)
        assert (link_of(persons, player)["status"], link_of(persons, player)["feb"]) == ("linked", "feb:101")

    def test_a_brother_with_the_same_initial_in_the_same_club_is_not_a_candidate_regression(self, doc, sample):
        """#1404: seven automatic links joined two people whose given names, written in full on both sides, are different: the key only has the initial and brothers share the surnames and the club."""
        player = cadete(doc)[0]
        given, *surnames = player["name"].split()
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], rosters=[roster(100, " ".join([given[0] + "XANDRA", *surnames]), "2011-09-09")], competitions=COMPETITIONS)
        assert link_of(persons, player) is None

    def test_two_brothers_with_the_same_initial_are_told_apart_by_the_given_name(self, doc, sample):
        """They were two candidates and the case waited in the queue, with nothing that a person needs to look at."""
        player = cadete(doc)[0]
        given, *surnames = player["name"].split()
        game = feb_game(sample, [(100, feb_name(player), player["clubs"][0]), (101, feb_name(player), player["clubs"][0])])
        persons = feb_persons([game], rosters=[roster(100, " ".join([given[0] + "XANDRA", *surnames]), "2011-09-09"), roster(101, player["name"], "2012-01-10")], competitions=COMPETITIONS)
        assert (link_of(persons, player)["status"], link_of(persons, player)["feb"]) == ("linked", "feb:101")

    @pytest.mark.parametrize("fbcyl, feb", [
        ("MARIA JOSE GARCIA LOPEZ", "MARIA GARCIA LOPEZ"), ("JOSE GARCIA LOPEZ", "MARIA JOSE GARCIA LOPEZ"),        # one of them shortens a compound given name
        ("MARIA JOSE GARCIA LOPEZ", "Mª JOSE GARCIA LOPEZ"),                                                         # an abbreviation is not a name
        ("M. GARCIA LOPEZ", "MARTA GARCIA LOPEZ"), ("(REF) MARTA GARCÍA LÓPEZ", "MARTA GARCIA LOPEZ"),
        ("MARIA GARCIA LOPEZ", "MARIA GARCIA"),                                                                      # one surname on one side
    ])
    def test_a_given_name_that_is_shortened_or_not_written_does_not_contradict(self, fbcyl, feb):
        assert not another_given_name([fbcyl], [feb]) and not another_given_name([feb], [fbcyl])

    def test_a_person_written_with_two_given_names_is_another_only_when_none_agrees(self):
        assert another_given_name(["MARIA GARCIA LOPEZ"], ["MARTA GARCIA LOPEZ"]) and not another_given_name(["MARIA GARCIA LOPEZ"], ["MARTA GARCIA LOPEZ", "MARIA GARCIA LOPEZ"])
        assert not another_given_name(["MARIA GARCIA LOPEZ"], []) and not another_given_name([], [])

    def test_without_a_known_category_or_birth_the_age_does_not_exclude_anybody(self, doc, sample):
        unknown = copy.deepcopy(doc)
        unknown["_competition"] = "no-esta-en-el-catalogo"
        player = fbcyl_players([unknown], AGES)[0]
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], rosters=[roster(100, player["name"], "1993-05-01")], competitions=COMPETITIONS)
        assert link_of(persons, player)["status"] == "linked"


class TestTheFullNameAndTheBirth:
    def test_the_full_name_with_a_birth_that_fits_corroborates_when_the_club_does_not(self, doc, sample):
        player = cadete(doc)[0]
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")])], rosters=[roster(100, player["name"], "2011-09-09")], competitions=COMPETITIONS)
        link = link_of(persons, player)
        assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:100", "name+birth")

    def test_a_person_known_only_by_the_roster_can_be_linked_by_the_full_name(self, doc):
        player = cadete(doc)[0]
        assert link_of(feb_persons([], rosters=[roster(100, player["name"], "2011-09-09")], competitions=COMPETITIONS), player)["status"] == "linked"

    def test_the_full_name_is_no_evidence_when_feb_has_another_person_with_it(self, doc, sample):
        """Real case: two ``MARIA GARCIA RODRIGUEZ`` born in 2008 in the FEB rosters. If FEB itself repeats the full name, it identifies nobody."""
        player = cadete(doc)[0]
        rosters = [roster(100, player["name"], "2011-09-09"), roster(200, player["name"], "1990-01-01")]
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")])], rosters=rosters, competitions=COMPETITIONS)
        assert link_of(persons, player)["status"] == "review"

    def test_the_same_key_with_another_club_and_no_birth_goes_to_review_when_the_surnames_are_not_unique(self, sample, players):
        """Two sisters of the real fixture (``E MARIN LUENGO`` and ``S MARIN LUENGO``) share both surnames: the name alone does not tell which one is the person of FEB."""
        player = named(players, "E MARIN LUENGO")
        link = link_among(feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")])], competitions=COMPETITIONS), players, player)
        assert link["status"] == "review" and link["feb"] is None and [c["feb"] for c in link["candidates"]] == ["feb:100"]

    def test_a_compound_given_name_finds_the_initial_form_of_feb(self, doc, sample):
        """FBCYL ``MARIA JOSE GARCIA LOPEZ`` is FEB's ``M. GARCIA LOPEZ``: the surnames are the last words."""
        compound = copy.deepcopy(doc)
        first = compound["stats"]["teams"][0]["players"][0]
        given, *surnames = first["name"].split()
        first["name"] = " ".join([given, "JOSE", *surnames])
        player = next(p for p in fbcyl_players([compound], AGES) if p["uuid"] == first["uuid"])
        persons = feb_persons([feb_game(sample, [(100, f"{given[0]}. {' '.join(surnames)}", player["clubs"][0])])], competitions=COMPETITIONS)
        assert link_of(persons, player)["status"] == "linked"


class TestEachCandidateBringsItsProof:
    """#1408: the proof was only looked for when there was ONE candidate; with two, the case went to the queue although one had the club and the full name and the other nothing."""

    ELSEWHERE = "CLUB DISTINTO DEL TODO"

    def link(self, sample, player, clubs, rosters=()):
        """The link of ``player`` with a person of FEB in each of ``clubs`` (``feb:100``, ``feb:101``...), all of them with her name as FEB writes it."""
        games = [feb_game(sample, [(100 + i, feb_name(player), club)]) for i, club in enumerate(clubs)]
        return link_of(feb_persons(games, rosters=rosters, competitions=COMPETITIONS), player)

    def test_the_only_one_with_the_club_is_linked(self, sample, players):
        link = self.link(sample, players[0], [self.ELSEWHERE, players[0]["clubs"][0]])
        assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:101", "name+club")

    def test_the_only_one_with_the_full_name_and_a_birth_that_fits_is_linked(self, doc, sample):
        player = cadete(doc)[0]
        link = self.link(sample, player, [self.ELSEWHERE, "OTRO CLUB"], [roster(101, player["name"], "2011-09-09")])
        assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:101", "name+birth")

    @pytest.mark.parametrize("homonym", [False, True])
    def test_of_two_with_the_club_the_only_one_with_her_full_name_too_is_linked(self, doc, sample, homonym):
        """Also when FEB repeats that full name in another club: the name alone would be no proof, with the club it tells the two apart."""
        player = cadete(doc)[0]
        rosters = [roster(101, player["name"], "2011-09-09"), *([roster(300, player["name"], "2011-01-01")] if homonym else [])]
        link = self.link(sample, player, [player["clubs"][0], player["clubs"][0]], rosters)
        assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:101", "name+club")

    def test_the_link_keeps_the_others_for_whoever_rejects_it_regression(self, doc, sample, players):
        """#1418: a rejected link left the player with nobody, although the rule had seen somebody else."""
        club = players[0]["clubs"][0]
        link = self.link(sample, players[0], [self.ELSEWHERE, club, "OTRO CLUB"])
        assert link["feb"] == "feb:101" and link["candidates"] == [{"feb": "feb:100", "shared": []}, {"feb": "feb:102", "shared": []}]
        assert "candidates" not in self.link(sample, players[0], [club])
        player = cadete(doc)[0]                                                                       # both have her club, and one of them her full name
        link = self.link(sample, player, [player["clubs"][0], player["clubs"][0]], [roster(101, player["name"], "2011-09-09")])
        assert link["feb"] == "feb:101" and [(c["feb"], bool(c["shared"])) for c in link["candidates"]] == [("feb:100", True)]

    def test_the_club_of_one_and_the_full_name_of_the_other_contradict_each_other(self, doc, sample):
        player = cadete(doc)[0]
        assert self.link(sample, player, [player["clubs"][0], self.ELSEWHERE], [roster(101, player["name"], "2011-09-09")])["status"] == "review"

    def test_two_with_the_same_proofs_go_to_review(self, doc, sample):
        player = cadete(doc)[0]
        rosters = [roster(100, player["name"], "2011-09-09"), roster(101, player["name"], "2011-01-01")]
        assert self.link(sample, player, [player["clubs"][0], player["clubs"][0]], rosters)["status"] == "review"


class TestTheAnswer:
    def test_two_persons_of_feb_that_fit_with_no_proof_go_to_review(self, sample, players):
        player = players[0]
        games = [feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")]), feb_game(sample, [(101, feb_name(player), "OTRO CLUB DISTINTO")])]
        link = link_of(feb_persons(games, competitions=COMPETITIONS), player)
        assert link["status"] == "review" and link["feb"] is None and sorted(c["feb"] for c in link["candidates"]) == ["feb:100", "feb:101"]

    def test_a_review_says_the_name_and_the_clubs_of_the_player_so_the_staff_can_recognise_her(self, sample, players):
        player = players[0]
        games = [feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")]), feb_game(sample, [(101, feb_name(player), "OTRO CLUB DISTINTO")])]
        link = link_of(feb_persons(games, competitions=COMPETITIONS), player)
        assert link["status"] == "review" and link["name"] == player["name"] and link["clubs"] == player["clubs"]

    def test_a_link_says_the_name_and_the_clubs_of_the_player_so_a_rejection_can_send_it_to_the_queue_regression(self, sample, players):
        player = players[0]
        link = link_of(feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], competitions=COMPETITIONS), player)
        assert link["status"] == "linked" and link["name"] == player["name"] and link["clubs"] == player["clubs"]

    def test_a_key_that_is_not_in_feb_has_no_link(self, sample, players):
        persons = feb_persons([feb_game(sample, [(100, feb_name(players[0]), players[0]["clubs"][0])])], competitions=COMPETITIONS)
        assert link_fbcyl(persons, players[5:6]) == []

    def test_the_answer_does_not_depend_on_the_order_of_the_inputs(self, sample, players):
        persons = feb_persons([feb_game(sample, [(100 + i, feb_name(p), p["clubs"][0]) for i, p in enumerate(players[:6])])], competitions=COMPETITIONS)
        assert link_fbcyl(persons, players) == link_fbcyl(persons, list(reversed(players)))


class TestUniqueName:
    """#1327: a single candidate of the same sex whose last two surnames are UNIQUE among the persons of FEB and the players of FBCYL is linked without club or birth (``name+unique``). It was left to the review
    queue on 18/11/2026; with the queue read-only the real cases (a sponsor that changes the club, a player written with the initial only) never got resolved."""

    def test_a_unique_pair_of_surnames_with_one_candidate_links_without_club_or_birth(self, sample, players):
        player = named(players, "A ANTOLIN ORTIZ")
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")])], competitions=COMPETITIONS)
        link = link_among(persons, players, player)
        assert (link["status"], link["feb"], link["method"], link["shared"]) == ("linked", "feb:100", "name+unique", ["ANTOLIN", "ORTIZ"])

    def test_the_sisters_of_fbcyl_with_the_same_surnames_are_not_unique(self, sample, players):
        player = named(players, "E MARIN LUENGO")
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")])], competitions=COMPETITIONS)
        assert link_among(persons, players, player)["status"] == "review"

    def test_a_person_of_feb_with_the_same_surnames_and_another_initial_makes_the_pair_not_unique_and_a_late_one_degrades_the_link(self, sample, players):
        """A brother or a sister of FEB with the same two surnames (any initial, any sex): the link that was unique goes back to review when it appears."""
        player = named(players, "A ANTOLIN ORTIZ")
        alone = feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")])], competitions=COMPETITIONS)
        brother = feb_game(sample, [(200, "J. ANTOLIN ORTIZ", "OTRO CLUB")], competition="PRIMERA FEB")
        with_brother = feb_persons([feb_game(sample, [(100, feb_name(player), "CLUB DISTINTO DEL TODO")]), brother], competitions=COMPETITIONS)
        assert (link_among(alone, players, player)["status"], link_among(with_brother, players, player)["status"]) == ("linked", "review")

    def test_a_person_of_feb_whose_sex_is_unknown_is_not_linked_by_the_unique_name(self, players):
        """The sex of a FEB person comes from the competitions she played; a person only known by the rosters has none, and without the sex the pair of surnames is not enough."""
        player = named(players, "A ANTOLIN ORTIZ")
        persons = feb_persons([], rosters=[roster(100, "ANA ANTOLIN ORTIZ", "1995-01-01")], competitions=COMPETITIONS)
        assert persons["feb:100"]["genders"] == []
        assert link_among(persons, players, player)["status"] == "review"

    def test_a_name_with_one_surname_is_not_a_pair(self, doc, sample):
        single = copy.deepcopy(doc)
        first = single["stats"]["teams"][0]["players"][0]
        first["name"] = "ALBA SILJADE"
        players = fbcyl_players([single], AGES)
        player = next(p for p in players if p["uuid"] == first["uuid"])
        persons = feb_persons([feb_game(sample, [(100, "A. SILJADE", "CLUB DISTINTO DEL TODO")])], competitions=COMPETITIONS)
        assert link_among(persons, players, player)["status"] == "review"

    def test_a_compound_given_name_counts_the_last_two_surnames(self, sample, players):
        player = named(players, "MARIA INES FERNANDEZ COTRINA")
        persons = feb_persons([feb_game(sample, [(100, "M. FERNANDEZ COTRINA", "CLUB DISTINTO DEL TODO")])], competitions=COMPETITIONS)
        link = link_among(persons, players, player)
        assert (link["status"], link["method"], link["shared"]) == ("linked", "name+unique", ["FERNANDEZ", "COTRINA"])

    def test_the_club_still_wins_as_the_method_and_the_unique_pair_only_fills_in_where_nothing_corroborated(self, sample, players):
        player = named(players, "A ANTOLIN ORTIZ")
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], competitions=COMPETITIONS)
        assert link_among(persons, players, player)["method"] == "name+club"

    def test_the_answer_does_not_depend_on_the_order_of_the_players(self, sample, players):
        persons = feb_persons([feb_game(sample, [(100 + i, feb_name(p), "CLUB DISTINTO DEL TODO") for i, p in enumerate(players)])], competitions=COMPETITIONS)
        assert link_fbcyl(persons, players) == link_fbcyl(persons, list(reversed(players)))


class TestTheCommand:
    """``--source fbcyl --archive DIR --ext DIR``: the FBCYL and FEB games of the archive, the FEB rosters of the external archive and the catalogue give ``links/fbcyl.json``."""

    @pytest.fixture()
    def folders(self, tmp_path, doc, players, sample):
        from src.market.roster_store import write_season

        archive, ext = tmp_path / "archive", tmp_path / "ext"
        archive.mkdir()
        with gzip.open(archive / "FBCYL_test.jsonl.gz", "wt", encoding="utf-8") as handle:
            handle.write(json.dumps(doc) + "\n")
        with gzip.open(archive / "LF_test.jsonl.gz", "wt", encoding="utf-8") as handle:
            handle.write(json.dumps(feb_game(sample, [(100 + i, feb_name(p), p["clubs"][0]) for i, p in enumerate(full_form(players)[:2])])) + "\n")
        write_season(ext / "rosters", "2026", [roster(300, full_form(players)[2]["name"], "2000-01-01")], teams=["1"])
        return archive, ext

    @pytest.fixture()
    def cli(self):
        import sys

        sys.path.insert(0, str(ROOT))
        import run_identity_links
        return run_identity_links

    def test_it_links_and_a_second_run_changes_no_byte(self, cli, folders, capsys):
        archive, ext = folders
        args = ["--source", "fbcyl", "--archive", str(archive), "--ext", str(ext)]
        assert cli.main(args) == 0 and "3 linked, 0 to review" in capsys.readouterr().out          # two by the club, one by the full name in the roster (senior: any adult birth fits)
        first = (ext / "links" / "fbcyl.json").read_bytes()
        cli.main(args)
        assert (ext / "links" / "fbcyl.json").read_bytes() == first

    def test_the_sex_of_a_game_is_the_one_of_its_collection_not_of_the_old_name_of_its_page_regression(self, cli, folders, players, sample):
        """#1406: ``LIGA EBA`` (Tercera FEB, men) is not in the catalogue, so its players had no sex and one of them was linked to a woman of the same key and club."""
        archive, ext = folders
        player = full_form(players)[3]
        with gzip.open(archive / "TERCERA_FEB_2021_2022_Liga_Regular_~C3~9Anico.jsonl.gz", "wt", encoding="utf-8") as handle:
            handle.write(json.dumps(feb_game(sample, [(400, feb_name(player), player["clubs"][0])], competition="LIGA EBA")) + "\n")
        assert cli.main(["--source", "fbcyl", "--archive", str(archive), "--ext", str(ext)]) == 0
        assert player["id"] not in {l["external"] for l in json.loads((ext / "links" / "fbcyl.json").read_text(encoding="utf-8"))["links"]}

    @pytest.fixture()
    def only_in_the_boxes(self, cli, folders, sample):
        """``run(name, *decisions)``: the command with ``feb:500``, whom no roster lists, in a game of the archive with that name and the decisions of the staff, on her if they say nobody else; it gives the queue."""
        from src.market.review_queue import read_review_links, review_queue

        archive, ext = folders

        def run(name, *decisions):
            with gzip.open(archive / "LF_test_2.jsonl.gz", "wt", encoding="utf-8") as handle:
                handle.write(json.dumps(feb_game(sample, [(500, name, "CLUB DISTINTO DEL TODO")])) + "\n")
            staff = [{"source": "fbcyl", "external": external, "feb": "".join(feb) or "feb:500", "status": status, "reason": "Visto", "by": "staff"} for external, status, *feb in decisions]
            (ext / "decisions").mkdir()
            (ext / "decisions" / "links.json").write_text(json.dumps({"format": 1, "decisions": staff}), encoding="utf-8")
            assert cli.main(["--source", "fbcyl", "--archive", str(archive), "--ext", str(ext)]) == 0
            return review_queue(read_review_links(ext), [])["sources"]["fbcyl"]
        return run

    @pytest.mark.parametrize("decisions, group", [([], "items"), (["rejected"], "decided")])
    def test_a_candidate_who_is_only_in_the_boxes_reaches_the_queue_with_her_name_regression(self, only_in_the_boxes, players, decisions, group):
        """#1410: with 0 minutes she has no published row and her team did not list her, so the queue showed ``feb:500`` and nobody can decide on a number. The link knows the name: it is why she is a candidate."""
        player = named(players, "E MARIN LUENGO")                                      # her sister is in the same game: the surnames are not unique
        (item,) = only_in_the_boxes("E. MARIN LUENGO", *[(player["id"], status) for status in decisions])[group]
        assert (item["external"], [(c["feb"], c["name"]) for c in item["candidates"]]) == (player["id"], [("feb:500", "E. MARIN LUENGO")])

    def test_a_player_whose_link_is_rejected_waits_with_the_others_the_rule_saw_regression(self, only_in_the_boxes, players):
        """#1418: she had no link and no candidates, so she was not in the queue and no screen could say who she is. The rule links her by the club to ``feb:100``."""
        player = full_form(players)[0]
        queue = only_in_the_boxes(feb_name(player), (player["id"], "rejected", "feb:100"))
        assert [(i["external"], [(c["feb"], c["name"]) for c in i["candidates"]]) for i in queue["items"]] == [(player["id"], [("feb:500", feb_name(player))])]
        assert [(i["external"], [c["feb"] for c in i["candidates"]]) for i in queue["decided"]] == [(player["id"], ["feb:100"])]            # and the rejection can be undone there

    def test_a_decision_on_who_is_only_in_the_boxes_holds_when_no_rule_proposes_her(self, only_in_the_boxes, players):
        """She exists: the decision is an orphan only when the person is not in the archive any more. The rule links this player to another person, by the club."""
        (item,) = only_in_the_boxes("X. OTRO NOMBRE", (full_form(players)[0]["id"], "linked"))["decided"]
        assert [(c["feb"], c["name"], c.get("orphan")) for c in item["candidates"]] == [("feb:500", "X. OTRO NOMBRE", None)] and item["method"] == "staff"

    def test_without_the_archive_it_is_an_error(self, cli, tmp_path):
        assert cli.main(["--source", "fbcyl", "--ext", str(tmp_path)]) == 1


@pytest.mark.parametrize("group, born, fits", [
    ("U12", "2015-03-01", True), ("U12", "2014-01-01", True), ("U12", "2013-12-31", False),       # minibásket of the season 2026: born in 2014 or later (one year of tolerance)
    ("U14", "2012-06-01", True), ("U14", "2011-12-31", False),
])
def test_minibasket_and_infantil_players_have_an_upper_age_like_cadete_and_junior(group, born, fits):
    """#1025: the widened catalogue brings U12 and U14: a birth that cannot be of that category discards the FEB person (it was «unknown» and discarded nobody)."""
    assert age_fits({"periods": [[group, 2026]]}, {"births": [born]}) is fits


class TestTheCategoryAndTheSeasonGoTogether:
    """#1125: categories and seasons were two sets and the age fitted if ANY pair did: a U16 who also plays senior was linked to her 22-year-old sister."""

    SENIOR = next(c for c, g in AGES.items() if g == "senior")

    def both_categories(self, doc):
        young, adult = copy.deepcopy(doc), copy.deepcopy(doc)
        young["_competition"], adult["_competition"] = CADETE, self.SENIOR
        return full_form(fbcyl_players([young, adult], AGES))[0]

    def test_a_u16_who_also_plays_senior_is_not_her_adult_sister_regression(self, doc, sample):
        player = self.both_categories(doc)
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], rosters=[roster(100, player["name"] + " MAYOR", "2004-02-01")], competitions=COMPETITIONS)

        assert {"U16", "senior"} <= set(player["age_groups"])
        assert link_of(persons, player) is None

    def test_a_young_player_who_plays_up_keeps_her_link(self, doc, sample):
        """Born in 2011 she is a cadete and can play senior: every pair fits."""
        player = self.both_categories(doc)
        persons = feb_persons([feb_game(sample, [(100, feb_name(player), player["clubs"][0])])], rosters=[roster(100, player["name"], "2011-09-09")], competitions=COMPETITIONS)

        assert link_of(persons, player)["status"] == "linked"
