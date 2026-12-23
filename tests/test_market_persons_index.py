"""The index person -> competitions of ``talent-data`` (#1141, F2b of #1109).

The profile and the comparison of Talent loaded EVERY competition of the league of the player (129 sealed files, 15.7 MB, opened and parsed in the main thread) to show one person. The
publication now says where each person has rows: a few sealed shards (``persons``), a person in the shard of the CRC-32 of his id, so a profile reads one small shard and only the competitions
he is in. The shards are sealed like the rows (same scope) and keep their bytes when nothing they say changed (a corrected box score does not change who played where).
"""
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_market_publish import CHALLENGE, LF2, _open, _publish, _tree, connection  # noqa: E402,F401  (fixtures)

from src.market.contract import validate_talent_manifest  # noqa: E402
from src.market.persons_publish import SHARDS, shard_of  # noqa: E402


def _shard(out, manifest, person_id):
    return _open(out, manifest["persons"]["files"][shard_of(person_id)])


def _rows_by_key(out, manifest):
    return {e["key"]: _open(out, e)["rows"] for e in manifest["competitions"]}


def test_the_shard_of_a_person_is_the_crc32_of_his_id_and_does_not_change():
    """The browser computes it too (``market/data.ts``): these are pinned on both sides."""
    assert SHARDS == 32
    assert {p: shard_of(p) for p in ("feb:10101", "fbcyl:abc", "feb:1", "x")} == {"feb:10101": 1, "fbcyl:abc": 14, "feb:1": 12, "x": 3}
    assert all(shard_of(p) == zlib.crc32(p.encode("utf-8")) % SHARDS for p in ("é", "ñandú|2", "feb:99"))


def test_the_manifest_has_a_sealed_shard_per_slot_and_satisfies_the_contract(connection, tmp_path):
    manifest = _publish(connection, tmp_path)
    validate_talent_manifest(manifest)
    assert manifest["persons"]["shards"] == SHARDS and len(manifest["persons"]["files"]) == SHARDS
    assert all(f["file"].startswith("players/") and f["sha256"][:12] in f["file"] and {w["scope"] for w in f["wraps"]} == {manifest["scope"]} for f in manifest["persons"]["files"])


def test_each_person_is_in_the_shard_of_his_id_with_the_competitions_where_he_has_rows_and_nowhere_else(connection, tmp_path):
    manifest = _publish(connection, tmp_path)
    expected: dict = {}
    for key, rows in _rows_by_key(tmp_path, manifest).items():
        for row in rows:
            expected.setdefault(row["person_id"], set()).add(key)
    assert len(expected) > 4
    found: dict = {}
    for n, entry in enumerate(manifest["persons"]["files"]):
        shard = _open(tmp_path, entry)
        assert shard["format"] == 1 and shard["shard"] == n
        for person, keys in shard["persons"].items():
            assert shard_of(person) == n, "a person is only in the shard of his id"
            assert keys == sorted(keys) and len(keys) == len(set(keys))
            found[person] = set(keys)
    assert found == expected


def test_a_person_with_rows_in_two_competitions_lists_both(connection, tmp_path):
    manifest = _publish(connection, tmp_path, names=(LF2, CHALLENGE))
    both = {r["person_id"] for r in _open(tmp_path, next(e for e in manifest["competitions"] if e["competition"] == "L.F.-2"))["rows"]} & \
           {r["person_id"] for r in _open(tmp_path, next(e for e in manifest["competitions"] if e["competition"] == "LF CHALLENGE"))["rows"]}
    assert both
    person = sorted(both)[0]
    assert len(_shard(tmp_path, manifest, person)["persons"][person]) == 2


def test_a_second_run_keeps_every_byte_and_a_corrected_box_score_does_not_touch_the_shards(connection, tmp_path):
    first = _publish(connection, tmp_path)
    before = _tree(tmp_path)
    _publish(connection, tmp_path)
    assert _tree(tmp_path) == before
    game = connection.client["BASKETBALL"][CHALLENGE].find_one({})
    game["BOXSCORE"]["TEAM"][0]["PLAYER"][0]["pts"] = "99"
    connection.client["BASKETBALL"][CHALLENGE].replace_one({"_id": game["_id"]}, game)
    second = _publish(connection, tmp_path)
    assert second["persons"] == first["persons"]                                      # the rows changed, not who played where


def test_a_new_competition_changes_only_the_shards_of_the_persons_it_has_and_the_old_files_go(connection, tmp_path):
    first = _publish(connection, tmp_path, names=(LF2,))
    second = _publish(connection, tmp_path, names=(LF2, CHALLENGE))
    changed = {n for n, (a, b) in enumerate(zip(first["persons"]["files"], second["persons"]["files"])) if a["file"] != b["file"]}
    assert changed and len(changed) <= SHARDS
    on_disk = {f"players/{p.name}" for p in (tmp_path / "players").glob("*.json")}
    assert {f["file"] for f in second["persons"]["files"]} <= on_disk
    assert not {f["file"] for n, f in enumerate(first["persons"]["files"]) if n in changed} & on_disk, "what changed leaves no orphan"
    assert all(first["persons"]["files"][n] == second["persons"]["files"][n] for n in range(SHARDS) if n not in changed)


def test_a_publication_without_competitions_has_no_index(connection, tmp_path):
    manifest = _publish(connection, tmp_path, names=[])
    assert "persons" not in manifest
    validate_talent_manifest(manifest)
