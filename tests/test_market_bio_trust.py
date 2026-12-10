"""How far each field of the bio can be trusted (#1316, phase 1 of the business plan): ``bio_trust`` says per field ``verified`` (two or more DIFFERENT sources agree), ``single`` (one source says it),
``declared`` (the position FEB leaves to the club: only FEB says it) or ``staff`` (decided in ``decisions/bio.json``, #1027); a field nobody says is not there. FEB repeats the same height in every season: several
rosters of FEB are still ONE source. Heights within the tolerance of ``bio.HEIGHT_CONFLICT_CM`` agree."""
import pytest

from src.market.bio import HEIGHT_CONFLICT_CM
from src.market.bio_decisions import parse_decisions
from src.market.season_rows import attach_bio


def _row(person="feb:1", team="10", league="feb"):
    return {"person_id": person, "team_id": team, "league": league, "name": "A. B C"}


def _roster(person="feb:1", team="10", season="2025", **over):
    return {"person_id": person, "season": season, "team_id": team, "name": "ANA BEATRIZ CASTRO", "birth": "2004-05-06", "height": 178, "position": "Base", "nationality": "ESPAÑA", **over}


def _external(source="fiba", season="2025", **over):
    return {"source": source, "season": season, "birth": "2004-05-06", "height": 178, "nationality": "ESPAÑA", **over}


def _trust(rosters, external=None, decisions=None, linked=None, row=None):
    (out,) = attach_bio([row or _row()], rosters, "2025", external={"feb:1": external or []}, linked=linked, decisions=decisions)
    return out["bio_trust"]


def test_only_feb_says_it_the_position_is_declared_by_the_club_and_the_rest_is_one_source():
    assert _trust([_roster()]) == {"birth": "single", "height": "single", "nationality": "single", "position": "declared"}


def test_a_second_source_that_agrees_verifies_the_fields_it_says_and_leaves_the_others_alone():
    trust = _trust([_roster()], [_external(height=179)])                                  # FIBA has no position: it stays declared by the club
    assert trust == {"birth": "verified", "height": "verified", "nationality": "verified", "position": "declared"}


def test_a_position_that_two_sources_say_is_verified():
    assert _trust([_roster(position="Pívot")], [_external(source="acb", position="Center")])["position"] == "verified"


@pytest.mark.parametrize("other,expected", [(HEIGHT_CONFLICT_CM, "verified"), (HEIGHT_CONFLICT_CM + 1, "single")])
def test_the_heights_agree_up_to_the_tolerance_of_the_bio_and_not_beyond(other, expected):
    assert _trust([_roster(height=178)], [_external(height=178 + other)])["height"] == expected


def test_sources_that_disagree_do_not_verify_each_other():
    trust = _trust([_roster(nationality="ESPAÑA", birth="2004-05-06")], [_external(nationality="FRANCIA", birth="2004-05-07")])
    assert trust["nationality"] == "single" and trust["birth"] == "single"


def test_the_same_height_in_several_seasons_of_feb_is_one_source_not_a_verification():
    assert _trust([_roster(season="2025"), _roster(season="2024", team="11"), _roster(season="2023", team="12")])["height"] == "single"


def test_two_external_sources_that_agree_verify_without_feb():
    trust = _trust([], [_external(source="fiba"), _external(source="acb")])
    assert trust["height"] == "verified" and trust["birth"] == "verified"


def test_what_nobody_says_is_not_in_the_trust_and_there_is_no_roster_no_trust():
    assert _trust([_roster(height=None, position=None)]) == {"birth": "single", "nationality": "single"}
    assert _trust([]) == {}


def test_a_staff_decision_is_staff_and_the_other_fields_keep_theirs():
    decisions = parse_decisions([{"person_id": "feb:1", "field": "position", "value": "Pívot", "reason": "Es pívot", "source": "staff"}])
    trust = _trust([_roster()], decisions=decisions)
    assert trust["position"] == "staff" and trust["height"] == "single"


def test_a_staff_decision_on_a_field_nobody_says_is_staff_too():
    decisions = parse_decisions([{"person_id": "feb:1", "field": "height", "value": 203, "reason": "Medida en el club", "source": "staff"}])
    assert _trust([_roster(height=None)], decisions=decisions)["height"] == "staff"


def test_a_fbcyl_row_linked_to_a_feb_person_takes_the_trust_of_that_person():
    (row,) = attach_bio([_row("fbcyl:abc", league="fbcyl")], [_roster()], "2025", external={"feb:1": [_external()]}, linked={"fbcyl:abc": "feb:1"})
    assert row["bio_trust"]["height"] == "verified" and row["bio_trust"]["position"] == "declared"


def test_a_fbcyl_player_nobody_links_has_no_trust_at_all():
    (row,) = attach_bio([_row("fbcyl:abc", league="fbcyl")], [], "2025")
    assert row["bio_trust"] == {}
