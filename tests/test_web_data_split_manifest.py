"""The manifest of ``web-data`` in pieces (#1140, F2b of #1109): a small root and one manifest per competition.

``index.json`` weighed 3.1 MB (12 sections × 423 entries, 1.6 MB of base64 wraps that do not compress) and every session downloaded it before anything else. Now the root
(``schema`` 2) lists the competitions with what the selector reads and the name of their own manifest (``competitions/``, plain, named after its hash like every other file, about 7 KB);
a page loads the root and the manifest of its competition. The publication builds and RETURNS the whole («logical») manifest as before, ``read_logical`` rebuilds it from the files, and a
publication in the old format (schema 1) is still read as the previous one so that the first run after the change does not seal everything again.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.local_data.contract import ContractError, LEGACY_SCHEMA, validate_competition, validate_manifest, validate_root  # noqa: E402
from src.local_data.split_manifest import read_logical  # noqa: E402
from src.local_data.web_data import SCHEMA, SECTIONS, publish_web_data  # noqa: E402
from tests.test_local_web_data import FBCYL, FEB, MASTER, cheap_lineups, handler  # noqa: E402,F401  (fixtures)


def _root(out: Path) -> dict:
    return json.loads((out / "index.json").read_text(encoding="utf-8"))


def _tree(out: Path) -> dict:
    return {str(p.relative_to(out)).replace("\\", "/"): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def _publish(handler, out, names=(FEB, FBCYL), **kw):
    return publish_web_data(handler, out, ScopedSealer(MASTER), list(names), **kw)


def test_the_root_lists_the_competitions_with_what_the_selector_reads_and_where_their_manifest_is(handler, tmp_path):
    _publish(handler, tmp_path, categories={FEB: {"category": "senior", "label": "LF2"}}, genders={FEB: "F"})
    root = _root(tmp_path)
    assert (root["schema"], root["v"]) == (SCHEMA, 2) and SCHEMA == 2 and root["open_key"]
    validate_root(root)
    assert sorted(r["collection"] for r in root["rows"]) == sorted([FEB, FBCYL])
    feb = next(r for r in root["rows"] if r["collection"] == FEB)
    assert (feb["league"], feb["gender"], feb["category"], feb["competition_label"]) == ("feb", "F", "senior", "LF2") and feb["games"] > 0
    assert set(feb["manifest"]) == {"file", "bytes", "sha256"} and feb["manifest"]["file"].startswith("competitions/")
    assert not {"wraps", "file"} & set(feb)                                          # what the selector does not read stays out: the wraps are 1.6 of the 3.1 MB
    assert not set(SECTIONS) & set(root) and "reports" not in root


def test_the_manifest_of_a_competition_has_its_rows_its_sections_and_its_report_index(handler, tmp_path):
    full = _publish(handler, tmp_path)
    root = _root(tmp_path)
    for info in root["rows"]:
        data = (tmp_path / info["manifest"]["file"]).read_bytes()
        manifest = json.loads(data)
        validate_competition(manifest)
        name = info["collection"]
        assert manifest["collection"] == name
        assert manifest["rows"] == next(r for r in full["rows"] if r["collection"] == name)
        assert manifest["reports"] == next(r for r in full["reports"] if r["collection"] == name)
        for section in SECTIONS:
            wanted = next((e for e in full.get(section, []) if e["collection"] == name), None)
            assert manifest["sections"].get(section) == wanted


def test_the_name_of_each_manifest_carries_the_hash_of_its_content_and_nothing_else_is_left_in_competitions(handler, tmp_path):
    import hashlib

    _publish(handler, tmp_path)
    root = _root(tmp_path)
    files = {i["manifest"]["file"] for i in root["rows"]}
    assert {f"competitions/{p.name}" for p in (tmp_path / "competitions").glob("*.json")} == files
    for info in root["rows"]:
        entry = info["manifest"]
        data = (tmp_path / entry["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"] and len(data) == entry["bytes"] and entry["sha256"][:12] in entry["file"]


def test_read_logical_gives_back_the_whole_manifest_that_the_publication_returns(handler, tmp_path):
    full = _publish(handler, tmp_path)
    validate_manifest(full)
    assert read_logical(tmp_path) == full
    assert full["schema"] == SCHEMA and "reports" in full and "rows" in full


def test_the_root_is_a_fraction_of_the_old_manifest(handler, tmp_path):
    full = _publish(handler, tmp_path)
    old = len(json.dumps(full, ensure_ascii=False, separators=(",", ":")))
    assert (tmp_path / "index.json").stat().st_size < old * 0.45                      # with two competitions and few sections; with 429 and twelve sections it is a 15th (3.1 MB to about 200 KB)


def test_a_second_publication_changes_no_byte_and_a_corrected_game_changes_only_its_competition_and_the_root(handler, tmp_path):
    _publish(handler, tmp_path)
    before = _tree(tmp_path)
    _publish(handler, tmp_path)
    assert _tree(tmp_path) == before
    handler.connection.client["BASKETBALL"][FEB].delete_one({})
    _publish(handler, tmp_path)
    after = _tree(tmp_path)
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    assert "index.json" in changed
    assert not [k for k in changed if k.startswith("competitions/") and "FBCYL" in k], "the other competition keeps its manifest byte for byte"
    assert [k for k in changed if k.startswith("competitions/") and "L_F_-2" in k]
    assert sum(1 for k in after if k.startswith("competitions/")) == 2, "the old manifest of the corrected competition is gone"


def test_a_publication_of_a_subset_keeps_the_manifests_of_the_rest(handler, tmp_path):
    _publish(handler, tmp_path)
    kept = {k: v for k, v in _tree(tmp_path).items() if k.startswith("competitions/") and "L_F_-2" in k}
    _publish(handler, tmp_path, names=(FBCYL,), keep_others=True)
    assert {c["collection"] for c in _root(tmp_path)["rows"]} == {FEB, FBCYL}
    assert {k: v for k, v in _tree(tmp_path).items() if k.startswith("competitions/") and "L_F_-2" in k} == kept


def test_the_manifests_of_a_competition_that_left_the_publication_are_removed(handler, tmp_path):
    _publish(handler, tmp_path)
    _publish(handler, tmp_path, names=(FEB,))
    assert [p.name for p in (tmp_path / "competitions").glob("*.json") if "FBCYL" in p.name] == []
    assert {c["collection"] for c in _root(tmp_path)["rows"]} == {FEB}


def test_a_previous_publication_in_the_old_format_is_the_base_of_the_next_one_and_nothing_is_sealed_again(handler, tmp_path):
    """The first run after the change: the branch holds the whole manifest (schema 1). Its files must keep their bytes or the whole branch would be rewritten for nothing."""
    full = _publish(handler, tmp_path)
    old = {**{k: v for k, v in full.items() if k != "schema"}, "schema": LEGACY_SCHEMA}
    files_before = {k: v for k, v in _tree(tmp_path).items() if not k.startswith("competitions/") and k != "index.json"}
    import shutil

    shutil.rmtree(tmp_path / "competitions")
    (tmp_path / "index.json").write_text(json.dumps(old, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    assert read_logical(tmp_path) == old
    _publish(handler, tmp_path)
    assert {k: v for k, v in _tree(tmp_path).items() if not k.startswith("competitions/") and k != "index.json"} == files_before
    assert _root(tmp_path)["schema"] == SCHEMA and (tmp_path / "competitions").is_dir()


@pytest.mark.parametrize("damage", ["schema", "missing_manifest", "unreadable_manifest"])
def test_read_logical_of_something_that_is_not_a_publication_is_nothing(handler, tmp_path, damage):
    _publish(handler, tmp_path)
    root = _root(tmp_path)
    if damage == "schema":
        (tmp_path / "index.json").write_text(json.dumps({**root, "schema": 99}), encoding="utf-8")
    elif damage == "missing_manifest":
        (tmp_path / root["rows"][0]["manifest"]["file"]).unlink()
    else:
        (tmp_path / root["rows"][0]["manifest"]["file"]).write_text("{not json", encoding="utf-8")
    assert read_logical(tmp_path) is None
    assert read_logical(tmp_path / "nowhere") is None


def test_the_contract_refuses_a_root_or_a_competition_that_does_not_say_what_it_must(handler, tmp_path):
    _publish(handler, tmp_path)
    root = _root(tmp_path)
    with pytest.raises(ContractError):
        validate_root({**root, "schema": 1})
    with pytest.raises(ContractError):
        validate_root({**root, "rows": [{**root["rows"][0], "manifest": {"file": "x"}}]})
    manifest = json.loads((tmp_path / root["rows"][0]["manifest"]["file"]).read_text(encoding="utf-8"))
    with pytest.raises(ContractError):
        validate_competition({k: v for k, v in manifest.items() if k != "rows"})


def test_a_competition_without_a_report_index_is_split_and_put_together_again(tmp_path):
    """A hand-made publication (the e2e of the preview) may have a competition with no reports: its manifest just does not say them."""
    from src.local_data.split_manifest import logical_from, split_manifest

    full = {"schema": SCHEMA, "v": 2, "rows": [{"collection": "A", "league": "feb", "games": 1, "file": "rows/a.json", "bytes": 1, "sha256": "x", "wraps": []}], "reports": [], **{s: [] for s in SECTIONS}}
    root, files = split_manifest(full)
    validate_root(root)
    for file, data in files.items():
        validate_competition(json.loads(data))
        assert "reports" not in json.loads(data)
    assert logical_from(lambda path: json.dumps(root).encode("utf-8") if path == "index.json" else files[path]) == full
