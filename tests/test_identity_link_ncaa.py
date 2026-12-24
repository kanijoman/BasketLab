"""The link of the NCAA players with FEB (#1293): by name, country, age by year of college and continuity of seasons, ``linked`` (#1329) only with a single candidate, its country AND its age; otherwise ``review`` for the staff.

The NCAA games carry no birth: the proofs come from the roster of ESPN (year of college, birth country) and from the FEB rosters (birth, nationality, seasons). Real cases of the archive:
Ariadna Termis (ESP, NCAA 2025) and Silvia Gonzalez (a homonym of a boy and of a girl of FEB: only one of them is her).
"""
import pytest

from src.market.identity_link_ncaa import AGE_OVER_YEARS, link_ncaa, ncaa_players, same_person_name, with_roster_facts


class TestTheNameOfAnAmericanWrittenSpanish:
    @pytest.mark.parametrize("ncaa,feb", [
        ("Silvia Gonzalez", "SILVIA GONZALEZ NAVARRO"),                       # ESPN writes the first surname only
        ("Agar Farres Garcia", "AGAR FARRES GARCIA"),
        ("Maria Jose Lopez", "MARIA JOSE LOPEZ PEREZ"),
        ("Elena Alvarez", "Elena Álvarez Castellanos"),                       # accents and case do not count
        ("Jana El Alfy", "JANA EL ALFY"),
        ("Silas Demary Jr.", "SILAS DEMARY"),                                 # a suffix is not a surname
    ])
    def test_the_same_given_name_and_the_surnames_in_order_are_one_name(self, ncaa, feb):
        assert same_person_name(ncaa, feb)

    @pytest.mark.parametrize("ncaa,feb", [
        ("Silvia Gonzalez", "SERGIO GONZALEZ FERNANDEZ"),                     # the initial of FBCYL's matching was enough here: not the given name
        ("Amparo Lopez", "ARTURO LOPEZ FERNANDEZ"),
        ("Silvia Gonzalez", "SILVIA NAVARRO GONZALEZ"),                       # the surnames out of order
        ("Silvia Navarro Gonzalez", "SILVIA GONZALEZ PEREZ"),                 # #1404: two automatic links had only the second surname of ESPN in common; the first one is another
        ("Silvia Navarro Gonzalez", "SILVIA PEREZ GONZALEZ"),
        ("Gonzalez", "SILVIA GONZALEZ"),                                      # one word is not a name
        ("", "SILVIA GONZALEZ"),
    ])
    def test_another_given_name_or_surnames_out_of_order_are_not(self, ncaa, feb):
        assert not same_person_name(ncaa, feb)


def person(name, birth, seasons=(2024,), nationalities=("ESPAÑA",), genders=("F",)):
    return {"names": [], "full_names": [name], "clubs": [], "genders": list(genders), "births": [birth], "seasons": list(seasons), "nationalities": list(nationalities)}


def player(pid, name, years=1, season=2025, country="ESP", sex="F"):
    return {"id": f"ncaa:{pid}", "names": [name], "sex": sex, "seasons": {season: years}, "countries": [country] if country else []}


FEB = {
    "feb:1": person("ARIADNA TERMIS CASAS", "2006-03-02"),
    "feb:2": person("SILVIA GONZALEZ NAVARRO", "2006-02-09"),
    "feb:3": person("SERGIO GONZALEZ FERNANDEZ", "2006-06-18", genders=("M",)),
}


class TestTheStrongEvidenceLinksTheRestIsAReview:
    def test_a_player_with_the_name_the_country_and_the_age_of_one_person_is_linked_to_her(self):
        [link] = link_ncaa(FEB, [player(1, "Silvia Gonzalez", years=1)])
        assert (link["status"], link["feb"], link["method"], link["external"]) == ("linked", "feb:2", "name+origin+age", "ncaa:1")
        assert link["shared"] == ["name", "country", "age", "continuity"] and link["name"] == "Silvia Gonzalez"

    def test_the_continuity_adds_but_is_not_required(self):
        persons = {"feb:2": person("SILVIA GONZALEZ NAVARRO", "2006-02-09", seasons=(2015,))}
        [link] = link_ncaa(persons, [player(1, "Silvia Gonzalez")])
        assert link["status"] == "linked" and "continuity" not in link["shared"]

    def test_without_the_country_the_age_alone_is_a_review(self):
        [link] = link_ncaa(FEB, [player(1, "Silvia Gonzalez", country=None)])
        assert link["status"] == "review" and link["feb"] is None and link["candidates"] == [{"feb": "feb:2", "shared": ["name", "age", "continuity"]}]

    def test_the_homonym_of_the_other_sex_and_given_name_is_not_a_candidate_regression(self):
        """Silvia Gonzalez of the NCAA (real case, 2025): FBCYL's initial would have offered Sergio too."""
        [link] = link_ncaa(FEB, [player(1, "Silvia Gonzalez")])
        assert link["status"] == "linked" and link["feb"] == "feb:2"                  # Sergio is no candidate, so she has a single one

    def test_the_one_that_is_the_only_candidate_of_two_players_is_linked_to_neither(self):
        links = link_ncaa(FEB, [player(1, "Silvia Gonzalez"), player(2, "Silvia Gonzalez Navarro")])
        assert [(l["status"], l["feb"]) for l in links] == [("review", None), ("review", None)]


class TestWhatRulesAPersonOut:
    @pytest.mark.parametrize("birth_year,fits", [(2025 - 1 - min(AGE_OVER_YEARS), True), (2025 - 1 - max(AGE_OVER_YEARS), True), (2025 - 1 - min(AGE_OVER_YEARS) + 1, False), (2025 - 1 - max(AGE_OVER_YEARS) - 1, False)])
    def test_the_borders_of_the_age_are_inside_and_one_year_beyond_is_out(self, birth_year, fits):
        persons = {"feb:2": person("SILVIA GONZALEZ NAVARRO", f"{birth_year}-06-01")}
        assert bool(link_ncaa(persons, [player(1, "Silvia Gonzalez", years=1)])) is fits

    def test_another_sex_rules_her_out(self):
        persons = {"feb:3": person("SILVIA GONZALEZ FERNANDEZ", "2006-06-18", genders=("M",))}
        assert link_ncaa(persons, [player(1, "Silvia Gonzalez", sex="F")]) == []

    def test_a_country_that_is_not_one_of_her_nationalities_rules_her_out_but_the_united_states_says_nothing(self):
        persons = {"feb:2": person("SILVIA GONZALEZ NAVARRO", "2006-02-09")}
        assert link_ncaa(persons, [player(1, "Silvia Gonzalez", country="FRA")]) == []
        usa = link_ncaa(persons, [player(1, "Silvia Gonzalez", country="USA")])
        assert [c["shared"] for l in usa for c in l["candidates"]] == [["name", "age", "continuity"]]            # no country proof, but age and continuity speak

    @pytest.mark.parametrize("espn, feb", [("SER", "SERBIA"), ("SS", "SUDÁN DEL SUR"), ("CGO", "R. DEL CONGO"), ("CGO", "REP. DEMOCRÁTICA DEL CONGO"), ("CD", "REP. DEMOCRÁTICA DEL CONGO"), ("USA", "ESTADOS UNIDOS")])
    def test_the_same_country_written_by_espn_and_by_feb_is_a_proof_regression(self, espn, feb):
        """#1405: «SER» was unknown, so the country said nothing of a Serbian. ESPN writes «Congo» for the two (10 of its 11 CGO were born in Kinshasa or Lubumbashi), and the United States is a proof when FEB says so."""
        facts = with_roster_facts({"feb:2": person("SILVIA GONZALEZ NAVARRO", "2006-02-09")}, [{"person_id": "feb:2", "season": "2024", "nationality": feb}])
        [link] = link_ncaa(facts, [player(1, "Silvia Gonzalez", country=espn)])
        assert link["status"] == "linked" and "country" in link["shared"]

    def test_a_country_espn_writes_its_own_way_rules_her_out_like_any_other(self):
        persons = {"feb:2": person("SILVIA GONZALEZ NAVARRO", "2006-02-09")}
        assert link_ncaa(persons, [player(1, "Silvia Gonzalez", country="SER")]) == []

    def test_a_country_of_feb_the_table_does_not_know_rules_nobody_out(self):
        """Review of #1415: it is kept as FEB writes it, and it was another country than any of ESPN's."""
        facts = with_roster_facts({"feb:2": person("SILVIA GONZALEZ NAVARRO", "2006-02-09")}, [{"person_id": "feb:2", "season": "2024", "nationality": "ISLAS VIRGENES"}])
        [link] = link_ncaa(facts, [player(1, "Silvia Gonzalez", country="SER")])
        assert [c["shared"] for c in link["candidates"]] == [["name", "age", "continuity"]]

    def test_only_the_name_is_not_enough(self):
        assert link_ncaa(FEB, [player(1, "Ariadna Termis", years=None, country=None)]) == []                      # no year of college, no country: nothing but the name

    def test_a_player_whose_country_ESPN_does_not_say_but_whose_age_and_seasons_fit_is_a_candidate(self):
        [link] = link_ncaa(FEB, [player(1, "Silvia Gonzalez", country=None)])
        assert link["candidates"][0]["shared"] == ["name", "age", "continuity"]

    def test_a_person_with_no_birth_or_no_nationality_is_not_ruled_out_but_needs_a_proof(self):
        persons = {"feb:9": person("SILVIA GONZALEZ NAVARRO", "", nationalities=())}
        persons["feb:9"]["births"] = []
        assert link_ncaa(persons, [player(1, "Silvia Gonzalez", country="ESP")]) == []                            # country unknown on FEB's side too: nothing speaks for her


class TestSeveralCandidatesAndDeterminism:
    def test_two_persons_of_the_same_name_are_both_offered_the_one_with_more_proofs_first(self):
        persons = {"feb:a": person("LUCIA NAVARRO GARCIA", "2006-01-01", seasons=(2024,)), "feb:b": person("LUCIA NAVARRO SEMPERE", "2006-02-02", seasons=(2020,))}
        [link] = link_ncaa(persons, [player(1, "Lucia Navarro")])
        assert [(c["feb"], c["shared"][-1]) for c in link["candidates"]] == [("feb:a", "continuity"), ("feb:b", "age")]

    def test_the_answer_does_not_depend_on_the_order_of_the_input(self):
        players = [player(2, "Ariadna Termis"), player(1, "Silvia Gonzalez")]
        assert link_ncaa(FEB, players) == link_ncaa(dict(reversed(list(FEB.items()))), list(reversed(players)))
        assert [l["external"] for l in link_ncaa(FEB, players)] == sorted(l["external"] for l in link_ncaa(FEB, players))

    def test_at_most_five_candidates_and_nothing_for_nobody(self):
        persons = {f"feb:{i}": person(f"LUCIA NAVARRO {s}", "2006-01-01") for i, s in enumerate(["A", "B", "C", "D", "E", "F", "G"])}
        [link] = link_ncaa(persons, [player(1, "Lucia Navarro")])
        assert len(link["candidates"]) == 5
        assert link_ncaa(FEB, []) == [] and link_ncaa({}, [player(1, "Silvia Gonzalez")]) == []


class TestTheInputsOfTheLink:
    def test_the_rows_of_the_roster_become_a_player_with_her_seasons_and_countries(self):
        rows = [{"person_id": "ncaa:7", "name": "Ariadna Termis", "sex": "F", "season": "2025", "years": 1, "country": "ESP"},
                {"person_id": "ncaa:7", "name": "Ariadna Termis", "sex": "F", "season": "2026", "years": 2, "country": "ESP"}]
        [p] = ncaa_players(rows)
        assert p == {"id": "ncaa:7", "names": ["Ariadna Termis"], "sex": "F", "seasons": {2025: 1, 2026: 2}, "countries": ["ESP"]}

    def test_the_seasons_and_nationalities_of_a_feb_person_come_from_her_rosters_in_the_style_of_feb(self):
        base = {"feb:1": {"names": [], "full_names": ["A B"], "clubs": [], "genders": [], "births": []}}
        rows = [{"person_id": "feb:1", "season": "2023", "nationality": "ESPAÑA"}, {"person_id": "feb:1", "season": "2024", "nationality": "ESP"}, {"person_id": "feb:1", "season": "", "nationality": None}]
        facts = with_roster_facts(base, rows)["feb:1"]
        assert facts["seasons"] == [2023, 2024] and facts["nationalities"] == ["ESPAÑA"]                         # «ESP» and «ESPAÑA» are one nationality
        assert with_roster_facts(base, [])["feb:1"]["seasons"] == []


def test_a_review_says_who_the_player_is_so_the_queue_can_show_her_regression():
    """#1338: the review of an NCAA player had only an external id, so the queue of the staff listed «ncaa:123» with nothing to recognise her by."""
    [link] = link_ncaa(FEB, [player(1, "Silvia Gonzalez", country=None)])
    assert link["status"] == "review" and link["name"] == "Silvia Gonzalez"
