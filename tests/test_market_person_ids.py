"""A person of FEB with several ids is ONE player of Talent (#1407): ``links/feb.json`` says which ids are somebody under another one, and the publication puts the id that stays in the rows, the zones, the rosters
and the decisions of the staff. The test league is published as it is and with the second half of the games of a player under a new id, as FEB does: both have to say the same."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_market_links_consume import _identities  # noqa: E402
from test_market_publish import FBCYL, LF2, _by, _open, _publish, _tree, connection  # noqa: E402,F401
from src.market.contract import validate_talent_manifest  # noqa: E402

SHE, OLD = "feb:10100", "feb:10199"
IDS = {OLD: SHE}
ROSTER = {"season": "2025", "team_id": "101", "name": "ANA PRUEBA UNO", "nationality": "ESPAÑA"}


def _with_a_new_id(connection):  # noqa: F811
    """Her first three games under ``10199``: the box, the play-by-play and the shots."""
    games = connection.client["BASKETBALL"][LF2]
    for game in list(games.find({"_id": {"$in": [9001, 9002, 9003]}})):
        games.replace_one({"_id": game["_id"]}, json.loads(json.dumps(game).replace('"10100"', '"10199"')))
    return connection


@pytest.fixture()
def renamed(connection):  # noqa: F811
    return _with_a_new_id(connection)


def _said(out, manifest):
    """Everything the competitions of FEB say: the rows and the zones."""
    entries = [e for e in manifest["competitions"] if e["league"] == "feb"]
    return [(e["key"], e["players"], _open(out, e)["rows"], _open(out, e["zones"])["players"]) for e in entries]


def test_a_player_whose_id_changed_in_the_season_is_published_as_if_it_had_not_regression(connection, tmp_path):  # noqa: F811
    whole = _said(tmp_path / "whole", _publish(connection, tmp_path / "whole", names=(LF2,)))
    _with_a_new_id(connection)
    split = _said(tmp_path / "split", _publish(connection, tmp_path / "split", names=(LF2,)))
    joined = _said(tmp_path / "joined", _publish(connection, tmp_path / "joined", names=(LF2,), links=IDS))
    assert joined == whole != split and any(r["person_id"] == OLD for _, _, rows, _ in split for r in rows)


def test_the_identities_say_the_old_id_so_a_saved_profile_is_still_hers(renamed, tmp_path):
    manifest = _publish(renamed, tmp_path, names=(LF2, FBCYL), links={**IDS, "feb:555": "feb:777", "fbcyl:34004-08": SHE})
    validate_talent_manifest(manifest)
    assert _identities(tmp_path, manifest) == {"format": 1, "links": {"fbcyl:34004-08": SHE, OLD: SHE}, "by_feb": {SHE: ["fbcyl|1129-1|2026"]}}          # ``feb:777`` has no published row: it says nothing


def test_the_old_id_of_who_only_has_rows_in_another_source_is_said_too(connection, tmp_path):  # noqa: F811
    """Review of #1415: she has a profile, with her games of FBCYL, and a list saved with the id FEB no longer uses has to open it."""
    manifest = _publish(connection, tmp_path, names=(FBCYL,), links={**IDS, "feb:555": "feb:777", "fbcyl:34004-08": SHE})
    assert _identities(tmp_path, manifest)["links"] == {"fbcyl:34004-08": SHE, OLD: SHE}


def test_what_the_rosters_and_the_staff_said_of_any_of_her_ids_is_hers(renamed, tmp_path):
    rosters = [{**ROSTER, "person_id": OLD, "season": "2024", "birth": "2004-05-06", "height": 178}, {**ROSTER, "person_id": SHE, "birth": None, "height": None, "dorsal": 7}]
    decided = {OLD: {"position": {"value": "Base"}, "nationality": {"value": "FRANCIA"}}, SHE: {"nationality": {"value": "ITALIA"}}}
    manifest = _publish(renamed, tmp_path, names=(LF2,), links=IDS, roster_rows=rosters, decisions=decided)
    row = next(r for r in _open(tmp_path, _by(manifest, "L.F.-2"))["rows"] if r["person_id"] == SHE)
    assert (row["birth"], row["height"], row["dorsal"], row["position"]) == ("2004-05-06", 178, 7, "Base")
    assert row["nationality"] == "ITALIA"                                       # with a decision on two of her ids, the one on the id that stays


def test_the_ids_of_the_other_sources_are_never_replaced(connection, tmp_path):  # noqa: F811
    """A linked player of FBCYL keeps the id of her rows and says who she is (``linked_to``): only the ids of FEB are one."""
    manifest = _publish(connection, tmp_path, names=(FBCYL,), links={"fbcyl:34004-08": SHE})
    assert {r["linked_to"] for r in _open(tmp_path, _by(manifest, "Primera Nacional Femenina"))["rows"] if r["person_id"] == "fbcyl:34004-08"} == {SHE}


def test_the_same_run_twice_keeps_every_byte(renamed, tmp_path):
    _publish(renamed, tmp_path, names=(LF2,), links=IDS)
    before = _tree(tmp_path)
    _publish(renamed, tmp_path, names=(LF2,), links=IDS)
    assert _tree(tmp_path) == before


def test_the_command_reads_the_ids_of_feb_with_the_links_of_the_other_sources(tmp_path):
    import run_talent_data

    (tmp_path / "links").mkdir()
    link = {"external": OLD, "status": "linked", "feb": SHE, "method": "name+team", "name": "A. PRUEBA UNO"}
    (tmp_path / "links" / "feb.json").write_text(json.dumps({"format": 1, "source": "feb", "links": [link]}), encoding="utf-8")
    assert run_talent_data.read_links(tmp_path) == IDS
