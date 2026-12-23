"""The review queue of the identity links, read-only (#980): the players of FBCYL and FIBA that the automatic rules did not decide, with their candidates in FEB, as ``talent-data`` publishes it as ``review``.

The rows are the ones the publication really writes (a FEB person has the rows of his competitions and seasons; the candidate of a link is a ``feb:`` person of them); the links are the documents
``links/<source>.json`` of the archive, with the review entries the linkers write. Nothing here links or decides: the staff decides elsewhere (``decisions/links.json``, #1027).
"""
import json

from src.market.contract import validate_talent_manifest
from src.market.link_decisions import apply_link_decisions
from src.market.publish import review_document
from src.market.review_queue import FORMAT, read_review_links, review_queue
from test_market_publish import connection  # noqa: F401  (the fixture of the real publication)


def _row(person, name, season, team="1", birth="2004-05-06", team_name="CB EJEMPLO"):
    """A published row of a FEB person, with the keys the publication gives (``person_id``, ``name``, ``birth``, ``season``, ``team_id``, ``team_name``)."""
    return {"person_id": person, "name": name, "birth": birth, "season": season, "team_id": team, "team_name": team_name, "competition": "L.F.-2"}


def _review(external, name, candidates, **over):
    """A review entry as ``identity_link`` writes it: the player, the method and the candidates with the words they share."""
    return {"external": external, "status": "review", "feb": None, "method": "birth+name", "name": name, "birth": "2004-05-06", "clubs": [], "shared": [], "candidates": candidates, **over}


def test_each_review_says_its_player_and_each_candidate_with_the_name_team_and_season_of_feb():
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])]}}
    rows = [_row("feb:1", "ANA LOPEZ SEGUNDA", "2025", team_name="CB OTRO")]
    doc = review_queue(links, rows)
    item = doc["sources"]["fiba"]["items"][0]
    assert item == {"external": "fiba:9", "name": "ANA LÓPEZ", "birth": "2004-05-06", "clubs": [], "method": "birth+name",
                    "candidates": [{"feb": "feb:1", "name": "ANA LOPEZ SEGUNDA", "birth": "2004-05-06", "team": "CB OTRO", "season": "2025", "shared": ["LOPEZ"]}]}


def test_a_candidate_with_aliases_says_them_and_one_without_has_no_key(tmp_path):
    """#1370: the other FEB ids of the same person travel with the candidate, so a proposal can acknowledge them."""
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": [], "aliases": ["feb:8"]}, {"feb": "feb:2", "shared": []}])]}}
    first, second = review_queue(links, [_row("feb:1", "ANA", "2025"), _row("feb:2", "ANA B", "2025")])["sources"]["fiba"]["items"][0]["candidates"]
    assert first["aliases"] == ["feb:8"] and "aliases" not in second


def test_a_candidate_that_has_no_published_row_keeps_its_id_and_says_no_name():
    links = {"fbcyl": {"links": [_review("fbcyl:x", "MARTA RUIZ", [{"feb": "feb:404", "shared": ["RUIZ"]}], clubs=["CB A"])]}}
    cand = review_queue(links, [])["sources"]["fbcyl"]["items"][0]["candidates"][0]
    assert cand == {"feb": "feb:404", "name": None, "birth": None, "team": None, "season": None, "shared": ["RUIZ"]}


def test_a_person_in_several_seasons_is_written_as_in_his_latest_one():
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])]}}
    rows = [_row("feb:1", "ANA LOPEZ VIEJA", "2023", team_name="CB VIEJO"), _row("feb:1", "ANA LOPEZ NUEVA", "2025", team_name="CB NUEVO")]
    cand = review_queue(links, rows)["sources"]["fiba"]["items"][0]["candidates"][0]
    assert (cand["name"], cand["team"], cand["season"]) == ("ANA LOPEZ NUEVA", "CB NUEVO", "2025")


def test_only_the_reviews_are_in_the_queue_and_a_linked_or_empty_source_is_not():
    links = {
        "fiba": {"links": [{"external": "fiba:1", "status": "linked", "feb": "feb:1", "shared": ["ANA", "LOPEZ"]}, _review("fiba:2", "LUCÍA DÍAZ", [{"feb": "feb:2", "shared": ["DIAZ"]}])]},
        "fbcyl": {"links": []},
    }
    doc = review_queue(links, [])
    assert [i["external"] for i in doc["sources"]["fiba"]["items"]] == ["fiba:2"]
    assert "fbcyl" not in doc["sources"]


def test_a_player_whose_candidates_were_all_rejected_leaves_the_queue_regression():
    """#1399: the staff says «no es esta persona» of every candidate, the link stays ``review`` with nobody to choose and the queue listed it for ever. The links are the ones of the real decisions."""
    links = [_review("fbcyl:a", "ANA", [{"feb": "feb:1", "shared": []}, {"feb": "feb:2", "shared": []}]), _review("fbcyl:b", "BEA", [{"feb": "feb:3", "shared": []}]),
             {"external": "fbcyl:c", "status": "linked", "feb": "feb:4", "method": "name+club", "shared": ["CLUB"], "name": "CLARA", "clubs": []}]
    no = lambda external, feb: {"source": "fbcyl", "external": external, "feb": feb, "status": "rejected", "reason": "otra persona", "by": "Club"}
    decided = lambda *decisions: {"fbcyl": {"links": apply_link_decisions(links, decisions, "fbcyl", ["feb:1", "feb:2", "feb:3", "feb:4"])[0]}}
    one_left = review_queue(decided(no("fbcyl:a", "feb:1"), no("fbcyl:b", "feb:3")), [])
    assert [(i["external"], [c["feb"] for c in i["candidates"]]) for i in one_left["sources"]["fbcyl"]["items"]] == [("fbcyl:a", ["feb:2"])]
    assert review_queue(decided(no("fbcyl:a", "feb:1"), no("fbcyl:a", "feb:2"), no("fbcyl:b", "feb:3"), no("fbcyl:c", "feb:4")), []) is None       # nor the wrong automatic link the staff undid


def test_the_queue_is_in_the_order_of_the_external_ids_whatever_the_order_of_the_links():
    someone = [{"feb": "feb:1", "shared": []}]
    links = {"fbcyl": {"links": [_review("fbcyl:b", "B", someone), _review("fbcyl:a", "A", someone)]}}
    assert [i["external"] for i in review_queue(links, [])["sources"]["fbcyl"]["items"]] == ["fbcyl:a", "fbcyl:b"]


def test_nothing_to_review_is_no_queue_and_the_document_says_its_format():
    assert review_queue({"fiba": {"links": []}}, []) is None
    assert review_queue({"fiba": {"links": [_review("fiba:2", "X", [{"feb": "feb:2", "shared": []}])]}}, [])["format"] == FORMAT


def test_a_person_who_changed_team_between_seasons_is_written_as_in_the_later_one_regression():
    """The published rows carry no season (the competition has it): the queue must take it from each competition, or the latest team is a guess."""
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])]}}
    without_season = lambda **kw: {k: v for k, v in _row("feb:1", "ANA LOPEZ", season="", **kw).items() if k != "season"}
    rows_by_key = {"liga|2024": [without_season(team="900", team_name="CB VIEJO")], "liga|2025": [without_season(team="100", team_name="CB NUEVO")]}
    doc = review_document(rows_by_key, {"liga|2024": "2024", "liga|2025": "2025"}, links)
    cand = doc["sources"]["fiba"]["items"][0]["candidates"][0]
    assert (cand["team"], cand["season"]) == ("CB NUEVO", "2025")


def test_the_links_of_the_archive_are_read_per_source_and_a_missing_one_is_nobody(tmp_path):
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "fiba.json").write_text(json.dumps({"links": []}), encoding="utf-8")
    assert read_review_links(tmp_path) == {"fiba": {"links": []}}
    assert read_review_links(tmp_path / "no-such-archive") == {}


def test_the_publication_writes_the_queue_sealed_and_says_it_in_the_manifest(connection, tmp_path):
    """The real publication (``publish_talent_data``) with the review links: one sealed ``review`` file that the contract accepts, and no entry at all without a review."""
    from test_market_publish import FBCYL, LF2, _open, _publish

    links = {"fbcyl": {"links": [_review(f"fbcyl:{FBCYL}", "ZZ ARMONÍA", [{"feb": "feb:1", "shared": ["CLUB"]}])]}}
    manifest = _publish(connection, tmp_path, names=(LF2, FBCYL), review_links=links)
    validate_talent_manifest(manifest)
    doc = _open(tmp_path, manifest["review"])
    assert doc["sources"]["fbcyl"]["items"][0]["name"] == "ZZ ARMONÍA"
    assert "review" not in _publish(connection, tmp_path / "plain", names=(LF2, FBCYL))


def test_the_ncaa_players_waiting_are_in_the_queue_after_fiba_and_their_links_are_read_from_the_archive_regression(tmp_path):
    """#1338: after #1329 and #1330 the NCAA links are published but ``SOURCES`` listed FBCYL and FIBA only: the NCAA reviews were never seen."""
    ncaa = {"links": [{"external": "ncaa:7", "status": "review", "feb": None, "method": "name+origin+age", "name": "Silvia Gonzalez", "shared": [],
                       "candidates": [{"feb": "feb:2", "shared": ["name", "age", "continuity"]}]}]}
    links = {"ncaa": ncaa, "fiba": {"links": [_review("fiba:2", "LUCÍA DÍAZ", [{"feb": "feb:2", "shared": ["DIAZ"]}])]}}
    doc = review_queue(links, [_row("feb:2", "SILVIA GONZALEZ NAVARRO", "2025")])
    assert list(doc["sources"]) == ["fiba", "ncaa"]
    item = doc["sources"]["ncaa"]["items"][0]
    assert (item["external"], item["name"], item["method"]) == ("ncaa:7", "Silvia Gonzalez", "name+origin+age")
    assert item["candidates"][0]["name"] == "SILVIA GONZALEZ NAVARRO" and item["candidates"][0]["shared"] == ["name", "age", "continuity"]
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "ncaa.json").write_text(json.dumps(ncaa), encoding="utf-8")
    assert read_review_links(tmp_path) == {"ncaa": ncaa}
