"""The publication of vectors of FIBA with a calendar of groups (#1270): the EuroLeague Women 2026/27 as its event page was on 04/12/2026, through ``publish_external``.

``frontend/e2e/fiba-grupos.spec.ts`` serves ``tests/local_vectors/web_data_fiba`` as the ``web-data-ext`` branch. These tests check that it satisfies the contract, that it has the calendar of the two groups
of six (60 matches: the games between teams of different groups of origin of the second phase, and those carried over of the first) and that it still says what the exporter says today.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))
import generate_web_data_fiba as vectors  # noqa: E402

from src.live_prep.package_scopes import open_sealed, scope_key  # noqa: E402
from src.local_data.contract import validate_manifest  # noqa: E402
from src.local_data.split_manifest import read_logical  # noqa: E402


def _open(directory: Path, entry: dict) -> dict:
    envelope = json.loads((directory / entry["file"]).read_text(encoding="utf-8"))
    return json.loads(open_sealed(envelope, entry["wraps"], {"abierto": scope_key(vectors.SECRET, "abierto")}))


def _calendar(directory: Path) -> dict:
    manifest = read_logical(directory)
    [entry] = manifest["calendar"]
    return _open(directory, entry)


def test_the_committed_publication_satisfies_the_contract_and_has_the_calendar_of_the_two_groups():
    manifest = read_logical(vectors.OUT)
    validate_manifest(manifest)
    [row] = manifest["rows"]
    assert (row["collection"], row["league"], row["gender"]) == (vectors.COLLECTION, "fiba", "F")
    calendar = _calendar(vectors.OUT)
    groups = {}
    for match in calendar["matches"]:
        groups.setdefault(match["group"], []).append(match)
    assert (calendar["league"], calendar["games"], sorted(groups)) == ("fiba", 60, ["E", "F"])
    assert all(len(matches) == 30 for matches in groups.values()) and {m["start"] for m in calendar["matches"] if m["kind"] == "scheduled"} >= {"2026-12-16"}


def test_it_says_what_the_exporter_says_today(tmp_path):
    fresh = vectors.build(tmp_path)
    assert {r["collection"] for r in fresh["rows"]} == {vectors.COLLECTION}
    assert _calendar(tmp_path) == _calendar(vectors.OUT)
