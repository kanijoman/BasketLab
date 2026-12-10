"""Coverage of the bio of the Talent rows (#1314, phase 1 of the business plan): how many rows say position, height, birth and nationality per competition and season, and which persons
with most minutes are still missing a field (the ones to fix with ``decisions/bio.json``, #1027). Built over the rows of the REAL exporters (FEB and FBCYL), never a hand-made dict.
Photos are not in the rows (``photos_publish`` seals them apart) and are out of this report."""
import json
import random
import sys
from pathlib import Path

import pytest
from db_helpers import new_mock_db

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_vectors import fbcyl_games  # noqa: E402
from local_vectors.games import build_games  # noqa: E402
from src.local_data.export import export_collection  # noqa: E402
from src.market.bio_coverage import FIELDS, coverage_report, dump_report  # noqa: E402
from src.market.season_rows import attach_bio, season_player_rows  # noqa: E402


def _payload(name, games):
    collection = new_mock_db(name)[name]
    collection.insert_many(games)
    return export_collection(collection, name)


@pytest.fixture(scope="module")
def feb_rows():
    return season_player_rows([("g", _payload("LEAGUE", build_games()))])


@pytest.fixture(scope="module")
def fbcyl_rows():
    return season_player_rows([("g", _payload("FBCYL_X_2026_", fbcyl_games.build_games()))])


def _roster(row, **over):
    return {"person_id": row["person_id"], "season": "2025", "team_id": row["team_id"], "name": "NOMBRE COMPLETO", "birth": "2004-05-06", "height": 190, "position": "Base",
            "nationality": "ESPAÑA", "formacion": True, "dorsal": 7, **over}


def _with_bio(rows, holes):
    """Every row with a roster; ``holes`` maps a person id to the fields its roster leaves empty."""
    roster = [_roster(r, **{f: None for f in holes.get(r["person_id"], ())}) for r in rows]
    return attach_bio(rows, roster, "2025")


def test_the_share_of_rows_that_say_each_field_per_competition(feb_rows):
    first, second = feb_rows[0]["person_id"], feb_rows[1]["person_id"]
    rows = _with_bio(feb_rows, {first: ("height", "position"), second: ("height",)})
    report = coverage_report({"LF2|2025": rows})
    (entry,) = report["competitions"]
    n = len(rows)
    missing_height = sum(1 for r in rows if r["person_id"] in (first, second))
    missing_position = sum(1 for r in rows if r["person_id"] == first)
    assert entry["key"] == "LF2|2025" and entry["rows"] == n and set(entry["fields"]) == set(FIELDS)
    assert entry["fields"]["height"]["rows"] == n - missing_height
    assert entry["fields"]["position"]["rows"] == n - missing_position
    assert entry["fields"]["birth"]["rows"] == n and entry["fields"]["birth"]["pct"] == 100.0
    assert entry["fields"]["height"]["pct"] == round(100 * (n - missing_height) / n, 1)


def test_the_minutes_weighted_share_says_how_much_of_the_court_time_has_the_field(feb_rows):
    first = feb_rows[0]["person_id"]
    rows = _with_bio(feb_rows, {first: ("position",)})
    entry = coverage_report({"k": rows})["competitions"][0]
    total = sum(r["minutes"] for r in rows)
    lost = sum(r["minutes"] for r in rows if r["person_id"] == first)
    assert entry["fields"]["position"]["minutes_pct"] == round(100 * (total - lost) / total, 1)


def test_a_zero_or_empty_value_is_a_hole_and_never_data(feb_rows):
    rows = _with_bio(feb_rows, {})
    rows = [{**r, "height": 0, "position": "", "nationality": None} for r in rows]
    fields = coverage_report({"k": rows})["competitions"][0]["fields"]
    assert fields["height"]["rows"] == fields["position"]["rows"] == fields["nationality"]["rows"] == 0


def test_the_gaps_list_the_persons_with_most_minutes_first_and_say_what_each_one_misses(feb_rows):
    ordered = sorted({r["person_id"] for r in feb_rows})
    first, second = ordered[0], ordered[1]
    rows = _with_bio(feb_rows, {first: ("height",), second: ("height", "position")})
    gaps = coverage_report({"k": rows})["gaps"]
    by_person = {g["person_id"]: g for g in gaps}
    assert by_person[first]["missing"] == ["height"] and by_person[second]["missing"] == ["position", "height"]
    assert [g["minutes"] for g in gaps] == sorted((g["minutes"] for g in gaps), reverse=True)
    assert by_person[first]["minutes"] == sum(r["minutes"] for r in rows if r["person_id"] == first)
    assert all(g["missing"] for g in gaps)                                                   # a complete person is never a gap


def test_a_person_with_two_rows_misses_a_field_only_when_no_row_says_it(feb_rows):
    """The profile reads each field from any row of the person (``bioOf``): one row with the height is enough."""
    person = feb_rows[0]["person_id"]
    mine = [r for r in feb_rows if r["person_id"] == person]
    assert mine
    rows = [{**dict(mine[0]), "height": None}, {**dict(mine[0]), "team_id": "OTHER", "height": 188}]
    rows = [{**r, "position": "Base", "birth": "2004-05-06", "nationality": "ESPAÑA"} for r in rows]
    gaps = coverage_report({"a": rows[:1], "b": rows[1:]})["gaps"]
    assert gaps == []


def test_a_linked_fbcyl_row_counts_under_its_feb_person(fbcyl_rows, feb_rows):
    feb = feb_rows[0]["person_id"]
    fb = {**fbcyl_rows[0], "linked_to": feb, "height": None, "position": None, "birth": None, "nationality": None, "minutes": 600}
    own = {**feb_rows[0], "height": None, "position": "Base", "birth": "2004-05-06", "nationality": "ESPAÑA"}
    (gap,) = coverage_report({"fb": [fb], "feb": [own]})["gaps"]
    assert gap["person_id"] == feb and gap["missing"] == ["height"] and gap["competitions"] == ["fb", "feb"]
    assert gap["minutes"] == 600 + own["minutes"]


def test_the_limit_cuts_the_gaps_and_the_order_ties_break_by_person_id(feb_rows):
    rows = [{**r, "minutes": 100, "height": None} for r in feb_rows]
    gaps = coverage_report({"k": rows}, limit=2)["gaps"]
    assert len(gaps) == 2 and [g["person_id"] for g in gaps] == sorted(g["person_id"] for g in gaps)


def test_no_rows_no_competitions_no_gaps_and_an_empty_competition_does_not_divide_by_zero():
    assert coverage_report({}) == {"format": 1, "competitions": [], "gaps": [], "position_review": {"steps": 2.0, "rows": 0, "persons": []}}
    entry = coverage_report({"k": []})["competitions"][0]
    assert entry["rows"] == 0 and all(f["pct"] == 0.0 and f["minutes_pct"] == 0.0 for f in entry["fields"].values())


def test_zero_minutes_everywhere_does_not_divide_by_zero(feb_rows):
    rows = [{**r, "minutes": 0, "height": None} for r in feb_rows]
    entry = coverage_report({"k": rows})["competitions"][0]
    assert entry["fields"]["height"]["minutes_pct"] == 0.0


def test_the_same_input_in_any_order_gives_the_same_bytes_and_no_timestamp(feb_rows, fbcyl_rows):
    rows = _with_bio(feb_rows, {feb_rows[0]["person_id"]: ("height",)})
    shuffled = list(rows)
    random.Random(7).shuffle(shuffled)
    a = dump_report(coverage_report({"b": fbcyl_rows, "a": rows}))
    b = dump_report(coverage_report({"a": shuffled, "b": list(reversed(fbcyl_rows))}))
    assert a == b and a.endswith("\n") and "time" not in a
    assert [c["key"] for c in json.loads(a)["competitions"]] == ["a", "b"]


def test_fbcyl_rows_without_bio_are_all_holes_not_an_error(fbcyl_rows):
    fields = coverage_report({"fb": attach_bio(fbcyl_rows, [], "2026")})["competitions"][0]["fields"]
    assert all(f["rows"] == 0 for f in fields.values())


class TestExternalPhotos:
    """The photo, for the persons whose most recent photo is an external one (#1314: only those can be measured; FEB serves its own by id and nobody knows it exists without a request)."""

    def _rows(self, feb_rows):
        first = {r["person_id"]: r for r in reversed(feb_rows)}                                # one row per person
        return {"k": [{**first[p], "height": 190, "position": "Base", "birth": "2004-05-06", "nationality": "ESPAÑA", "minutes": 100} for p in sorted(first)[:3]]}

    def test_without_photos_the_report_has_no_photo_section_as_before(self, feb_rows):
        assert "photos" not in coverage_report(self._rows(feb_rows))

    def test_the_share_published_and_the_persons_whose_external_photo_could_not_be_had(self, feb_rows):
        rows = self._rows(feb_rows)
        a, b, c = sorted({r["person_id"] for r in rows["k"]})[:3]
        photos = {"expected": [a, b, c], "published": {a: {}}, "missing": {b: ["http://x/b.jpg"], c: ["http://x/c1.jpg", "http://x/c2.jpg"]}}
        report = coverage_report(rows, photos=photos)
        assert report["photos"]["expected"] == 3 and report["photos"]["published"] == 1 and report["photos"]["pct"] == 33.3
        assert [g["person_id"] for g in report["photos"]["gaps"]] == sorted([b, c])
        assert report["photos"]["gaps"][0]["urls"] == ["http://x/b.jpg"] and report["photos"]["gaps"][0]["name"]
        assert report["gaps"] == []                                                         # a person with every field and no external photo is a gap of the photos, never of the bio

    def test_nobody_expected_is_zero_percent_not_a_division_by_zero(self, feb_rows):
        photos = coverage_report(self._rows(feb_rows), photos={"expected": [], "published": {}, "missing": {}})["photos"]
        assert photos == {"expected": 0, "published": 0, "pct": 0.0, "gaps": []}

    def test_the_photo_gaps_are_the_same_bytes_in_any_order(self, feb_rows):
        rows = self._rows(feb_rows)
        ids = sorted({r["person_id"] for r in rows["k"]})
        one = {"expected": ids, "published": {}, "missing": {i: [f"u{i}"] for i in ids}}
        two = {"expected": list(reversed(ids)), "published": {}, "missing": dict(reversed(list(one["missing"].items())))}
        assert dump_report(coverage_report(rows, photos=one)) == dump_report(coverage_report(rows, photos=two))
