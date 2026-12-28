"""The review queue of the identity links, read-only (#980): the players of the external sources that the automatic rules did not decide, with their candidates in FEB, as ``talent-data`` publishes it as ``review``.

The rows are the ones the publication really writes, with the season and the competition of their entry of the manifest (``review_document``); the links are the documents ``links/<source>.json`` of the archive,
with the review entries the linkers write and the decisions of ``decisions/links.json`` as the run leaves them (``link_run.settle``). Nothing here links or decides.
"""
import json

from src.market.contract import validate_talent_manifest
from src.market.link_decisions import apply_link_decisions, parse_link_decisions
from src.market.link_run import settle
from src.market.publish import review_document
from src.market.review_queue import FORMAT, read_review_links, review_queue
from test_market_publish import connection  # noqa: F401  (the fixture of the real publication)


def _row(person, name, season, team="1", birth="2004-05-06", team_name="CB EJEMPLO", competition="L.F.-2"):
    """A published row as the queue reads it: what the publication says of the player and his team, with the season and the competition of its entry of the manifest."""
    return {"person_id": person, "name": name, "birth": birth, "season": season, "season_label": f"{season}/{int(season) + 1}", "team_id": team, "team_name": team_name, "competition": competition}


def _played(season, team, competition="L.F.-2"):
    return {"season": f"{season}/{season + 1}", "team": team, "competition": competition}


def _review(external, name, candidates, **over):
    """A review entry as ``identity_link`` writes it: the player, the method and the candidates with the words they share."""
    return {"external": external, "status": "review", "feb": None, "method": "birth+name", "name": name, "birth": "2004-05-06", "clubs": [], "shared": [], "candidates": candidates, **over}


def test_each_review_says_its_player_and_each_candidate_with_the_name_team_and_season_of_feb():
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])]}}
    rows = [_row("feb:1", "ANA LOPEZ SEGUNDA", "2025", team_name="CB OTRO"), _row("fiba:9", "ANA LÓPEZ", "2026", team_name="Spain", competition="FIBA U18 EuroBasket Women"), _row("feb:9", "NADIE", "2025")]
    doc = review_queue(links, rows)
    item = doc["sources"]["fiba"]["items"][0]
    assert item == {"external": "fiba:9", "name": "ANA LÓPEZ", "birth": "2004-05-06", "clubs": [], "method": "birth+name", "trail": [_played(2026, "Spain", "FIBA U18 EuroBasket Women")],
                    "candidates": [{"feb": "feb:1", "name": "ANA LOPEZ SEGUNDA", "birth": "2004-05-06", "trail": [_played(2025, "CB OTRO")], "shared": ["LOPEZ"]}]}


def test_a_candidate_with_aliases_says_them_and_one_without_has_no_key(tmp_path):
    """#1370: the other FEB ids of the same person travel with the candidate, so a proposal can acknowledge them."""
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": [], "aliases": ["feb:8"]}, {"feb": "feb:2", "shared": []}])]}}
    first, second = review_queue(links, [_row("feb:1", "ANA", "2025"), _row("feb:2", "ANA B", "2025")])["sources"]["fiba"]["items"][0]["candidates"]
    assert first["aliases"] == ["feb:8"] and "aliases" not in second


def test_a_candidate_nobody_knows_keeps_its_id_and_says_no_name():
    links = {"fbcyl": {"links": [_review("fbcyl:x", "MARTA RUIZ", [{"feb": "feb:404", "shared": ["RUIZ"]}], clubs=["CB A"])]}}
    item = review_queue(links, [])["sources"]["fbcyl"]["items"][0]
    assert item["candidates"] == [{"feb": "feb:404", "name": None, "birth": None, "trail": [], "shared": ["RUIZ"]}] and item["trail"] == []


def test_a_person_in_several_seasons_is_written_as_in_the_latest_one_and_says_everywhere_he_played_the_latest_first():
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])]}}
    rows = [_row("feb:1", "ANA LOPEZ VIEJA", "2023", team_name="CB VIEJO"), _row("feb:1", "ANA LOPEZ NUEVA", "2025", team="2", team_name="CB NUEVO"),
            _row("feb:1", "ANA LOPEZ NUEVA", "2025", team="1", team_name="CASTILLA Y LEÓN", competition="Selecciones autonómicas · Cadete femenino"), _row("feb:1", "ANA LOPEZ NUEVA", "2025", team="2", team_name="CB NUEVO")]
    for order in (rows, rows[::-1]):
        cand = review_queue(links, order)["sources"]["fiba"]["items"][0]["candidates"][0]
        assert cand["name"] == "ANA LOPEZ NUEVA"
        assert cand["trail"] == [_played(2025, "CB NUEVO"), _played(2025, "CASTILLA Y LEÓN", "Selecciones autonómicas · Cadete femenino"), _played(2023, "CB VIEJO")]          # the two rows of one team are one line


def test_a_candidate_on_a_roster_who_never_played_has_the_name_the_birth_and_the_team_of_the_roster_regression():
    """#1401: 14 of the 240 candidates (23/12/2026) had no published row and the queue showed only their number: nobody can decide on a number. The team is the one the rows of that season give the id."""
    links = {"fbcyl": {"links": [_review("fbcyl:x", "MARTA RUIZ", [{"feb": "feb:5", "shared": []}, {"feb": "feb:1", "shared": []}])]}}
    roster = [{"person_id": "feb:5", "season": "2023", "team_id": "9", "name": "MARTA RUIZ", "birth": None}, {"person_id": "feb:5", "season": "2024", "team_id": "1", "name": "MARTA RUIZ GIL", "birth": "2006-02-01"},
              {"person_id": "feb:1", "season": "2025", "team_id": "1", "name": "OTRO NOMBRE", "birth": "1999-01-01"}]
    rows = [_row("feb:1", "MARTA RUIZ SANZ", "2024", team_name="CB EJEMPLO")]
    bench, played = review_queue(links, rows, roster)["sources"]["fbcyl"]["items"][0]["candidates"]
    assert bench == {"feb": "feb:5", "name": "MARTA RUIZ GIL", "birth": "2006-02-01", "shared": [],
                     "trail": [{"season": "2024/2025", "team": "CB EJEMPLO", "competition": None}, {"season": "2023", "team": None, "competition": None}]}
    assert (played["name"], played["birth"]) == ("MARTA RUIZ SANZ", "2004-05-06")                  # who has rows is written as in them


def test_the_name_of_the_link_is_only_for_who_has_no_row_and_no_roster():
    """#1410: the boxes write ``M. RUIZ GIL``; the rows and the rosters know more."""
    links = {"fbcyl": {"links": [_review("fbcyl:x", "MARTA RUIZ", [{"feb": f"feb:{n}", "shared": [], "name": "M. RUIZ GIL"} for n in (1, 2, 3)])]}}
    roster = [{"person_id": "feb:2", "season": "2024", "team_id": "1", "name": "MARTA RUIZ GIL", "birth": None}]
    candidates = review_queue(links, [_row("feb:1", "MARTA RUIZ G.", "2024")], roster)["sources"]["fbcyl"]["items"][0]["candidates"]
    assert [c["name"] for c in candidates] == ["MARTA RUIZ G.", "MARTA RUIZ GIL", "M. RUIZ GIL"]


def test_a_candidate_that_already_is_another_player_of_the_same_source_says_who():
    """A FEB person is one player of FBCYL (644 links, one exception, 23/12/2026): the staff should know before giving him a second one."""
    taken = {"external": "fbcyl:a", "status": "linked", "feb": "feb:1", "method": "name+club", "shared": [], "name": "MARTA RUIZ GIL"}
    links = {"fbcyl": {"links": [taken, _review("fbcyl:b", "MARIO RUIZ GIL", [{"feb": "feb:1", "shared": []}, {"feb": "feb:2", "shared": []}])]},
             "fiba": {"links": [_review("fiba:7", "MARTA RUIZ", [{"feb": "feb:1", "shared": []}])]}}
    sources = review_queue(links, [])["sources"]
    assert [c.get("taken_by") for c in sources["fbcyl"]["items"][0]["candidates"]] == [["MARTA RUIZ GIL"], None]
    assert "taken_by" not in sources["fiba"]["items"][0]["candidates"][0]                          # another source: that is the point of linking


def _decision(external, feb, status="linked", **over):
    return {"source": external.split(":")[0], "external": external, "feb": feb, "status": status, "reason": "revisado", "by": "Administrador del proyecto", **over}


def _settled(root, links, decisions):
    """``links/fbcyl.json`` as ``run_identity_links.py`` leaves it for the publication: ``links`` are what the rules say and ``decisions`` what the staff wrote."""
    return {"fbcyl": settle(root, "fbcyl", links, parse_link_decisions(decisions))[0]}


def test_what_the_staff_decided_is_told_apart_with_the_people_of_each_decision_so_it_can_be_undone(tmp_path):
    links = [_review("fbcyl:a", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["CLUB"]}, {"feb": "feb:2", "shared": []}]), _review("fbcyl:b", "BEA GIL", [{"feb": "feb:2", "shared": []}, {"feb": "feb:3", "shared": []}]),
             _review("fbcyl:c", "EVA SANZ", [{"feb": "feb:3", "shared": []}])]
    decisions = [_decision("fbcyl:a", "feb:8", aliases=["feb:7"]), _decision("fbcyl:b", "feb:2", "rejected")]
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "feb.json").write_text(json.dumps({"links": [{"external": "feb:8", "status": "linked", "feb": "feb:1"}]}), encoding="utf-8")
    rows = [_row("feb:1", "ANA LOPEZ", "2025"), _row("fbcyl:a", "ANA LÓPEZ", "2026", team_name="CB A", competition="Junior")]
    block = review_queue(_settled(tmp_path, links, decisions), rows)["sources"]["fbcyl"]
    assert [(i["external"], [c["feb"] for c in i["candidates"]]) for i in block["items"]] == [("fbcyl:b", ["feb:3"]), ("fbcyl:c", ["feb:3"])]
    linked, rejected = block["decided"]                                                            # it was taken on another id of the person: the ids are the ones he has today, not the ones the decision knew
    assert linked == {"external": "fbcyl:a", "name": "ANA LÓPEZ", "birth": "2004-05-06", "clubs": [], "method": "staff", "trail": [_played(2026, "CB A", "Junior")],
                      "candidates": [{"feb": "feb:1", "name": "ANA LOPEZ", "birth": "2004-05-06", "trail": [_played(2025, "CB EJEMPLO")], "aliases": ["feb:8"]}]}
    assert (rejected["external"], [c["feb"] for c in rejected["candidates"]]) == ("fbcyl:b", ["feb:2"])


def test_who_the_rules_no_longer_see_is_decided_too_with_the_name_of_his_rows_or_none_and_no_birth_regression(tmp_path):
    """Review of #1402: a player with no candidate is not in the links and his decision could not be undone. His birth is not taken from his rows: a linked player has there the one of his FEB person, and next to it, it
    would look like a proof."""
    decisions = [_decision("fbcyl:played", "feb:1"), _decision("fbcyl:unknown", "feb:2", "rejected")]
    block = review_queue(_settled(tmp_path, [], decisions), [_row("fbcyl:played", "EVA SANZ", "2026", team_name="CB A", competition="Junior")])["sources"]["fbcyl"]
    nobody = {"birth": None, "clubs": [], "method": None}
    candidate = lambda feb: {"feb": feb, "name": None, "birth": None, "trail": [], "orphan": True}
    assert block == {"items": [], "decided": [{"external": "fbcyl:played", "name": "EVA SANZ", **nobody, "trail": [_played(2026, "CB A", "Junior")], "candidates": [candidate("feb:1")]},
                                              {"external": "fbcyl:unknown", "name": None, **nobody, "trail": [], "candidates": [candidate("feb:2")]}]}


def test_two_ids_of_feb_the_staff_separated_are_a_decided_case_to_undo_it():
    """#1413: a rule had joined them and the profile that said so has only one of them now. Neither waits and nobody else «is already» a person of FEB for having another id."""
    decisions = [{"external": "feb:8", "feb": "feb:1", "status": "rejected", "aliases": ["feb:7"]}]
    links = {"feb": {"links": [{"external": "feb:7", "status": "linked", "feb": "feb:1", "method": "name+birth", "name": "ANA LOPEZ", "teams": [["2023", "1"]]}], "decisions": decisions}}
    rows = [_row("feb:1", "ANA LOPEZ", "2025"), _row("feb:8", "ANA LOPEZ", "2022", team_name="CB OTRO")]
    block = review_queue(links, rows)["sources"]["feb"]
    assert block == {"items": [], "decided": [{"external": "feb:8", "name": "ANA LOPEZ", "birth": None, "clubs": [], "method": None, "trail": [_played(2022, "CB OTRO")],
                                               "candidates": [{"feb": "feb:1", "name": "ANA LOPEZ", "birth": "2004-05-06", "trail": [_played(2025, "CB EJEMPLO")], "aliases": ["feb:7"]}]}]}


def test_the_players_of_acb_wait_and_are_undone_as_the_ones_of_fiba():
    """#1413: a link of ACB is taken back from the profile too, and what is taken back has to be in the queue."""
    links = {"acb": {"links": [_review("acb:7", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])], "decisions": [{"external": "acb:9", "feb": "feb:2", "status": "rejected"}]}}
    block = review_queue(links, [])["sources"]["acb"]
    assert ([i["external"] for i in block["items"]], [i["external"] for i in block["decided"]]) == (["acb:7"], ["acb:9"])


def test_with_everything_decided_the_queue_is_still_published_because_it_is_where_a_decision_is_undone(tmp_path):
    links = [_review("fbcyl:a", "ANA", [{"feb": "feb:1", "shared": []}])]
    block = review_queue(_settled(tmp_path, links, [_decision("fbcyl:a", "feb:1", "rejected")]), [])["sources"]["fbcyl"]
    assert block["items"] == [] and [i["external"] for i in block["decided"]] == ["fbcyl:a"]
    assert "decided" not in review_queue(_settled(tmp_path, links, []), [])["sources"]["fbcyl"]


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
    one_left = review_queue(decided(no("fbcyl:a", "feb:1"), no("fbcyl:b", "feb:3")), [])         # the links alone, with no decisions to tell apart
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
    """The published rows carry neither their season nor their competition (the entry of the manifest has them): the queue must take them from there, or the latest team is a guess."""
    links = {"fiba": {"links": [_review("fiba:9", "ANA LÓPEZ", [{"feb": "feb:1", "shared": ["LOPEZ"]}])]}}
    row = lambda team, team_name: {"person_id": "feb:1", "name": "ANA LOPEZ", "birth": None, "team_id": team, "team_name": team_name}
    entries = [{"key": "liga|2024", "season": "2024", "season_label": "2024/2025", "competition": "C ESP CLUBES CAD FEM", "competition_label": "Campeonato de España de clubes · Cadete femenino"},
               {"key": "liga|2025", "season": "2025", "season_label": "2025/2026", "competition": "L.F.-2"}]
    doc = review_document({"liga|2024": [row("900", "CB VIEJO")], "liga|2025": [row("100", "CB NUEVO")]}, entries, links)
    assert doc["sources"]["fiba"]["items"][0]["candidates"][0]["trail"] == [_played(2025, "CB NUEVO"), _played(2024, "CB VIEJO", "Campeonato de España de clubes · Cadete femenino")]


def test_the_links_of_the_archive_are_read_per_source_and_a_missing_one_is_nobody(tmp_path):
    (tmp_path / "links").mkdir()
    for source in ("fiba", "acb", "feb"):
        (tmp_path / "links" / f"{source}.json").write_text(json.dumps({"links": []}), encoding="utf-8")
    assert read_review_links(tmp_path) == {"fiba": {"links": []}, "acb": {"links": []}, "feb": {"links": []}}
    assert read_review_links(tmp_path / "no-such-archive") == {}


def test_the_publication_writes_the_queue_sealed_and_says_it_in_the_manifest(connection, tmp_path):
    """The real publication (``publish_talent_data``) with the review links: one sealed ``review`` file that the contract accepts, and no entry at all without a review."""
    from test_market_publish import FBCYL, LF2, _open, _publish

    rows = {}
    _publish(connection, tmp_path / "rows", names=(LF2, FBCYL), on_rows=rows.update)
    mine, theirs = (next(r for r in group if r["league"] == league) for league in ("fbcyl", "feb") for group in rows.values() if group[0]["league"] == league)
    links = {"fbcyl": {"links": [_review(mine["person_id"], "ZZ ARMONÍA", [{"feb": theirs["person_id"], "shared": ["CLUB"]}, {"feb": "feb:bench", "shared": []}])]}}
    roster = [{"person_id": "feb:bench", "season": "2025", "team_id": theirs["team_id"], "name": "EN EL BANQUILLO", "birth": "2006-02-01"}]
    manifest = _publish(connection, tmp_path, names=(LF2, FBCYL), review_links=links, roster_rows=roster)
    validate_talent_manifest(manifest)
    doc = _open(tmp_path, manifest["review"])
    item = doc["sources"]["fbcyl"]["items"][0]
    assert item["name"] == "ZZ ARMONÍA" and item["trail"][0]["team"] == mine["team_name"]
    played, bench = item["candidates"]
    assert played["trail"][0] == {"season": "2025/2026", "team": theirs["team_name"], "competition": "L.F.-2"}
    assert (bench["name"], bench["trail"]) == ("EN EL BANQUILLO", [{"season": "2025/2026", "team": theirs["team_name"], "competition": None}])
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
