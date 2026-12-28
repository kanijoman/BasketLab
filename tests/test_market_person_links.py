"""The links of each person of FEB as ``talent-data`` publishes them (#1413, ``links``): who the publication says she is in the other sources and under which other ids of FEB, by which rule and with what in common, so the
staff can say from her profile that one of them is somebody else.

The links are the documents ``links/<source>.json`` as the linkers write them and the rows the published ones, with the season and the competition of their entry of the manifest. The case of two ids of FEB is
the whole way: the test league with an id changed in the season, the command that joins them and the publication.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_market_person_ids import OLD, SHE, renamed  # noqa: E402,F401
from test_market_publish import FBCYL, LF2, _open, _publish, _tree, connection  # noqa: E402,F401
from test_market_review_queue import _played, _row  # noqa: E402
from src.market.contract import validate_talent_manifest  # noqa: E402
from src.market.person_links import person_links  # noqa: E402

ALL = {"feb:1", "feb:2", "feb:3"}


def _linked(external, feb, method, **over):
    return {"external": external, "status": "linked", "feb": feb, "method": method, "shared": [], "name": "ANA LÓPEZ", **over}


FIBA = _linked("fiba:9", "feb:1", "birth+name", birth="2004-05-06", shared=["ANA", "LOPEZ"])
CLUB = _linked("fbcyl:x", "feb:1", "name+club", clubs=["CB A"], shared=["CB"])


def _of(links, rows=(), persons=ALL):
    document = person_links(links, rows, persons)
    return document and document["persons"]


def test_each_link_of_a_person_says_who_it_is_there_where_he_played_and_what_the_rule_saw():
    rows = [_row("feb:1", "ANA LOPEZ SEGUNDA", "2025"), _row("fbcyl:x", "ANA LÓPEZ", "2026", team_name="CB A", competition="Junior", birth="2001-01-01")]
    [fbcyl, fiba] = _of({"fiba": {"links": [FIBA]}, "fbcyl": {"links": [CLUB]}}, rows)["feb:1"]
    assert fbcyl == {"source": "fbcyl", "external": "fbcyl:x", "name": "ANA LÓPEZ", "birth": None, "clubs": ["CB A"], "method": "name+club", "shared": ["CB"], "trail": [_played(2026, "CB A", "Junior")]}
    assert fiba == {"source": "fiba", "external": "fiba:9", "name": "ANA LÓPEZ", "birth": "2004-05-06", "clubs": [], "method": "birth+name", "shared": ["ANA", "LOPEZ"], "trail": []}


def test_another_id_of_feb_says_the_teams_where_it_was_as_the_rows_of_the_person_name_them():
    """Her rows are all under the id that stays (#1407): what each id brought is only in its link."""
    other = _linked("feb:8", "feb:1", "name+team", name="A. LOPEZ SEGUNDA", teams=[["2023", "9"], ["2024", "1"]])
    [link] = _of({"feb": {"links": [other]}}, [_row("feb:1", "ANA LOPEZ SEGUNDA", "2024", team_name="CB EJEMPLO")])["feb:1"]
    assert (link["source"], link["external"], link["name"], link["method"], link["shared"]) == ("feb", "feb:8", "A. LOPEZ SEGUNDA", "name+team", [])
    assert link["trail"] == [{"season": "2024/2025", "team": "CB EJEMPLO", "competition": None}, {"season": "2023", "team": None, "competition": None}]


def test_two_players_of_a_source_that_are_the_same_person_are_both_said():
    """One of the two is wrong, the publication joins neither (``link_conflict``) and this is where the staff says which."""
    assert [link["external"] for link in _of({"fbcyl": {"links": [CLUB, {**CLUB, "external": "fbcyl:y"}]}})["feb:1"]] == ["fbcyl:x", "fbcyl:y"]


def test_who_waits_and_who_has_no_profile_are_not_said_and_with_nobody_there_is_nothing_to_publish():
    waiting = {**CLUB, "status": "review", "feb": None, "candidates": [{"feb": "feb:1", "shared": []}]}
    assert _of({"fbcyl": {"links": [waiting, {**CLUB, "feb": "feb:404"}]}, "feb": {"links": []}}) is None and _of({}) is None
    assert list(_of({"fbcyl": {"links": [waiting, {**CLUB, "external": "fbcyl:y", "feb": "feb:2"}]}})) == ["feb:2"]


def test_the_links_of_a_person_are_always_in_the_same_order():
    documents = {"feb": {"links": [_linked("feb:8", "feb:1", "name+birth")]}, "ncaa": {"links": [_linked("ncaa:7", "feb:1", "name+origin+age")]}, "acb": {"links": [_linked("acb:7", "feb:1", "birth+name")]},
                 "fbcyl": {"links": [CLUB, {**CLUB, "external": "fbcyl:a"}]}, "fiba": {"links": [FIBA]}}
    order = ["fbcyl:a", "fbcyl:x", "fiba:9", "acb:7", "ncaa:7", "feb:8"]
    for links in (documents, dict(reversed(documents.items()))):
        assert [link["external"] for link in _of(links)["feb:1"]] == order


@pytest.fixture()
def archive(renamed, tmp_path):  # noqa: F811
    """What the daily run leaves before the publication: ``links/feb.json`` by its command, over the archive of the test league where Ana has two ids in one season, and a link of FBCYL."""
    import run_identity_links
    from src.local_data.archive import dump_archive

    root = tmp_path / "ext"
    dump_archive(renamed.client["BASKETBALL"], tmp_path / "archive", light=lambda name: False)
    assert run_identity_links.main(["--source", "feb", "--ext", str(root), "--archive", str(tmp_path / "archive")]) == 0
    (root / "links" / "fbcyl.json").write_text(json.dumps({"links": [{**CLUB, "external": "fbcyl:34004-08", "feb": SHE}]}), encoding="utf-8")
    return root


def test_the_publication_says_them_sealed_and_in_the_manifest_apart_from_what_every_profile_opens(archive, renamed, tmp_path):  # noqa: F811
    import run_talent_data

    publish = lambda out, **kw: _publish(renamed, out, names=(LF2, FBCYL), **kw)
    links, review = run_talent_data.read_links(archive), run_talent_data.read_review(archive)
    manifest = publish(tmp_path / "out", links=links, review_links=review)
    validate_talent_manifest(manifest)
    assert [w["scope"] for w in manifest["links"]["wraps"]] == [manifest["scope"]]
    document = _open(tmp_path / "out", manifest["links"])
    [fbcyl, other] = document["persons"][SHE]
    assert (document["format"], fbcyl["source"], fbcyl["trail"][0]["season"]) == (1, "fbcyl", "2026/2027")
    assert (other["external"], other["method"], other["trail"]) == (OLD, "name+team", [{"season": "2025/2026", "team": "ALPHA", "competition": None}])
    before = _tree(tmp_path / "out")
    publish(tmp_path / "out", links=links, review_links=review)
    assert _tree(tmp_path / "out") == before
    assert "links" not in publish(tmp_path / "out") and not [name for name in _tree(tmp_path / "out") if "links" in name]
