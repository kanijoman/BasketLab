"""The bio the NCAA lends (#1350): ESPN's rosters (``ncaa_roster_sweep``, ``ncaa-rosters/<season>.json``) say the height, the position and the birth country of every Division I player, which
the games do not carry.

- a player LINKED to a FEB person lends height and position to that person, so a height ESPN and FEB agree on is ``verified`` (it used to be ``single``: only FEB);
- the birth country is not a passport (a Spaniard can be born in the United States), so it never becomes a nationality of a FEB person;
- a player with no link shows what ESPN says of her own row, each field ``single`` (better a labelled single source than an empty field);
- only ``linked`` links count; no rosters is no bio, not an error.

The rosters are written by the real sweep from the real roster of UConn women (``roster_womens_41_2026``): Jana El Alfy (EGY, 196 cm, C) and KK Arnold (USA, 175 cm, G).
"""
import json

import pytest
from ncaa_helpers import fixture

from src.external.ncaa_page import parse_roster
from src.external.ncaa_roster_sweep import sweep_ncaa_rosters
from src.market.external_bio import ncaa_bio, read_external_bios
from src.market.roster_store import read_rosters
from src.market.season_rows import attach_bio

ROSTER = parse_roster(fixture("roster_womens_41_2026"))
EL_ALFY, ARNOLD = "ncaa:5125264", "ncaa:5174491"


class Espn:
    """ESPN with UConn (41) in the women's standings of 2025 and the real roster of its women."""

    def standings(self, sex, year):
        return {"41": {"name": "UConn", "conference_id": "1", "conference": "Big East"}} if (sex, year) == ("F", 2025) else {}

    def roster(self, sex, team, year):
        return ROSTER


def _sweep(root):
    sweep_ncaa_rosters(Espn(), root / "ncaa-rosters", [2025])
    return read_rosters(root / "ncaa-rosters")


def _ncaa_row(person=EL_ALFY, name="Jana El Alfy"):
    return {"person_id": person, "team_id": "ncaa:41", "league": "ncaa", "name": name}


def _feb_roster(**over):
    return {"person_id": "feb:1", "season": "2023", "team_id": "10", "name": "JANA EL ALFY", "birth": "2005-06-01", "height": "195", "position": None, "nationality": "ESP", **over}


def _links_file(root, *links):
    (root / "links").mkdir(exist_ok=True)
    (root / "links" / "ncaa.json").write_text(json.dumps({"format": 1, "source": "ncaa", "links": list(links)}), encoding="utf-8")


def _link(external, feb, status="linked"):
    return {"external": external, "status": status, "feb": feb if status == "linked" else None, "method": "country+age", "shared": []}


class TestLinkedToFeb:
    @pytest.mark.parametrize("row", [_ncaa_row(), {"person_id": "feb:1", "team_id": "10", "league": "feb", "name": "JANA EL ALFY"}], ids=["ncaa row", "feb row"])
    def test_a_height_espn_and_feb_agree_on_is_verified_regression(self, tmp_path, row):
        """#1350: the NCAA lent nothing, so a height ESPN (196) and FEB (195) agree on was ``single`` in the NCAA row and in the FEB one of the same person."""
        links = {EL_ALFY: "feb:1"}
        bio = attach_bio([row], [_feb_roster()], "2025", external=ncaa_bio(_sweep(tmp_path), links), linked=links)[0]
        assert bio["height"] == 196 and bio["bio_trust"]["height"] == "verified"

    def test_the_birth_country_is_not_a_nationality_of_the_feb_person(self, tmp_path):
        links = {EL_ALFY: "feb:1"}
        bio = attach_bio([_ncaa_row()], [_feb_roster()], "2025", external=ncaa_bio(_sweep(tmp_path), links), linked=links)[0]
        assert bio["nationality"] == "ESPAÑA" and bio["nationalities"] == ["ESPAÑA"]

    def test_the_position_feb_leaves_empty_comes_from_espn(self, tmp_path):
        links = {EL_ALFY: "feb:1"}
        bio = attach_bio([_ncaa_row()], [_feb_roster()], "2025", external=ncaa_bio(_sweep(tmp_path), links), linked=links)[0]
        assert (bio["position"], bio["position_group"], bio["bio_trust"]["position"]) == ("Pívot", "C", "single")


class TestNotLinked:
    def test_an_unlinked_row_shows_what_espn_says_of_her_each_field_single(self, tmp_path):
        bio = attach_bio([_ncaa_row()], [], "2025", external=ncaa_bio(_sweep(tmp_path), {}))[0]
        assert (bio["height"], bio["position"], bio["nationality"]) == (196, "Pívot", "EGIPTO")
        assert bio["bio_trust"] == {"height": "single", "position": "single", "nationality": "single"}
        assert bio["bio_from"] == {}                    # her own roster of the same season and team: not «from another record»

    def test_a_coarse_position_is_only_a_group(self, tmp_path):
        bio = attach_bio([_ncaa_row(ARNOLD, "KK Arnold")], [], "2025", external=ncaa_bio(_sweep(tmp_path), {}))[0]
        assert (bio["position"], bio["position_group"], bio["height"]) == (None, "G", 175)

    def test_another_season_of_espn_says_so(self, tmp_path):
        bio = attach_bio([_ncaa_row()], [], "2026", external=ncaa_bio(_sweep(tmp_path), {}))[0]
        assert bio["bio_from"]["height"] == "ncaa:2025"


class TestReadFromTheArchive:
    def test_the_archive_lends_the_bio_of_espn_to_the_linked_feb_person_and_to_every_player(self, tmp_path):
        import run_talent_data

        _sweep(tmp_path)
        _links_file(tmp_path, _link(EL_ALFY, "feb:1"), _link(ARNOLD, None, status="review"))
        bio = run_talent_data.read_external_bio(tmp_path)
        assert [(c["source"], c["season"], c["height"]) for c in bio["feb:1"]] == [("ncaa", "2025", 196)]
        assert "nationality" not in bio["feb:1"][0]
        assert bio[ARNOLD][0]["nationality"] == "USA"            # a review waits for the staff: she keeps only her own bio
        assert not any(c["source"] == "ncaa" for person, cs in bio.items() if person.startswith("feb:") and person != "feb:1" for c in cs)

    def test_rosters_without_links_still_give_each_player_her_own_bio(self, tmp_path):
        _sweep(tmp_path)
        bio = read_external_bios(tmp_path)
        assert bio[EL_ALFY][0]["height"] == 196 and not any(p.startswith("feb:") for p in bio)

    def test_no_rosters_is_no_bio_not_an_error(self, tmp_path):
        _links_file(tmp_path, _link(EL_ALFY, "feb:1"))
        assert read_external_bios(tmp_path) == {}

    def test_the_answer_does_not_depend_on_the_order_of_the_rows(self, tmp_path):
        rows = _sweep(tmp_path)
        links = {EL_ALFY: "feb:1"}
        assert ncaa_bio(rows, links) == ncaa_bio(list(reversed(rows)), links)


class TestPhoto:
    def test_the_linked_feb_person_gets_the_espn_photo_of_the_player_for_the_most_recent_source_to_win(self, tmp_path):
        """The most recent source wins, photo included (decision of 01/12/2026), as FIBA and ACB lend theirs (#1232): ESPN serves it by the id of the player."""
        bio = ncaa_bio(_sweep(tmp_path), {EL_ALFY: "feb:1"})
        assert bio["feb:1"][0]["photo"].endswith("/womens-college-basketball/players/full/5125264.png")

    def test_the_photo_comes_even_when_espn_says_neither_height_nor_position(self, tmp_path):
        """Review of #1373: the photo only needs the id of the player, so a roster row with no height and no position still lends it."""
        class Bare(Espn):
            def roster(self, sex, team, year):
                return [dict(p, height_cm=None, position=None) for p in ROSTER]

        sweep_ncaa_rosters(Bare(), tmp_path / "ncaa-rosters", [2025])
        bio = ncaa_bio(read_rosters(tmp_path / "ncaa-rosters"), {EL_ALFY: "feb:1"})
        assert [set(c) - {"source", "season", "team"} for c in bio["feb:1"]] == [{"photo"}]


class TestPositionAndGroup:
    def test_the_group_is_the_one_of_the_chosen_position_regression(self, tmp_path):
        """Review of #1373: FEB says Pívot (2023) and ESPN only the group G (2025, more recent): the row said «Pívot» but its group was G, so the search for centres left her out."""
        links = {ARNOLD: "feb:1"}
        bio = attach_bio([_ncaa_row(ARNOLD, "KK Arnold")], [_feb_roster(position="Pívot")], "2025", external=ncaa_bio(_sweep(tmp_path), links), linked=links)[0]
        assert (bio["position"], bio["position_group"]) == ("Pívot", "C")
