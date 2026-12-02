"""The generators of vectors do not seal blindly (#1184): they print which cases change with respect to the file they replace and check invariants of the data BEFORE writing it.

The expected values of the vectors are calculated by the Python code, so a bug of ``live_core`` would become the reference the web is then compared with. A diff that nobody reads and a file that is
always accepted would hide it: ``tests/vector_seal.py`` says what moved (by top-level key, with the first paths) and refuses to write a file whose data breaks an invariant of the domain (the score
never goes down, the clock agrees with the period, a probability is in (0, 1), the home court helps whoever has it and the other side of the same match is the complement).
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vector_seal import INVARIANTS, changes, forecast_violations, live_violations, seal  # noqa: E402

ROOT = Path(__file__).resolve().parent
LIVE = json.loads((ROOT / "live_vectors" / "vectors.json").read_text(encoding="utf-8"))
FORECAST = json.loads((ROOT / "local_vectors" / "forecast.json").read_text(encoding="utf-8"))


class TestChanges:
    def test_equal_data_has_no_changes(self):
        assert changes({"a": [1, {"b": 2}]}, {"a": [1, {"b": 2}]}) == []

    def test_says_the_path_of_each_value_that_changed_added_or_removed(self):
        old = {"unit": [{"r": 1}, {"r": 2}], "gone": 1, "same": 3}
        new = {"unit": [{"r": 1}, {"r": 5}, {"r": 7}], "new": 1, "same": 3}
        assert changes(old, new) == ["gone", "new", "unit[1].r", "unit[2]"]

    def test_a_value_of_another_type_is_a_change_and_the_order_of_the_keys_is_not(self):
        assert changes({"a": 1, "b": 2}, {"b": 2, "a": 1}) == []
        assert changes({"a": 1}, {"a": "1"}) == ["a"]
        assert changes({"a": None}, {"a": 0}) == ["a"]


class TestSeal:
    def test_writes_the_text_and_says_which_cases_moved(self, tmp_path, capsys):
        path = tmp_path / "v.json"
        path.write_text(json.dumps({"unit": [{"r": 1}, {"r": 2}], "engine": {"x": 1}}), encoding="utf-8")
        seal(path, {"unit": [{"r": 1}, {"r": 3}], "engine": {"x": 1}}, '{"new": true}\n')
        said = capsys.readouterr().out
        assert path.read_text(encoding="utf-8") == '{"new": true}\n'
        assert "v.json" in said and "1 change" in said and "unit[1].r" in said and "engine" not in said

    def test_a_file_that_does_not_change_says_so_and_is_not_touched(self, tmp_path, capsys):
        import os

        path = tmp_path / "v.json"
        path.write_text(json.dumps({"a": 1}), encoding="utf-8")
        os.utime(path, (1_000_000, 1_000_000))
        seal(path, {"a": 1}, '{"a": 1}')
        assert "unchanged" in capsys.readouterr().out and path.stat().st_mtime == 1_000_000

    def test_a_new_file_is_written_and_says_it_is_new(self, tmp_path, capsys):
        path = tmp_path / "new.json"
        seal(path, {"a": 1}, "{}\n")
        assert path.exists() and "new file" in capsys.readouterr().out

    def test_a_broken_invariant_refuses_to_write_and_names_it(self, tmp_path, capsys):
        path = tmp_path / "v.json"
        path.write_text('{"old": true}', encoding="utf-8")
        with pytest.raises(SystemExit) as stop:
            seal(path, {"a": 1}, "new\n", invariants=[lambda data: ["the score went down at checkpoint 3"]])
        assert stop.value.code != 0 and path.read_text(encoding="utf-8") == '{"old": true}'
        assert "the score went down at checkpoint 3" in capsys.readouterr().out

    def test_long_lists_of_changes_are_cut_with_the_total(self, tmp_path, capsys):
        path = tmp_path / "v.json"
        path.write_text(json.dumps({"k": list(range(100))}), encoding="utf-8")
        seal(path, {"k": list(range(1, 101))}, "x\n")
        said = capsys.readouterr().out
        assert "100 changes" in said and said.count("k[") <= 12


class TestLiveInvariants:
    def test_the_stored_vectors_keep_them(self):
        assert live_violations(LIVE) == []

    def test_a_score_that_goes_down_is_caught(self):
        broken = json.loads(json.dumps(LIVE))
        checkpoints = broken["expected"]["engine"]["checkpoints"]
        team = next(iter(checkpoints[5]["score"]))
        checkpoints[5]["score"][team] = checkpoints[4]["score"][team] - 1
        assert any("score" in v for v in live_violations(broken))

    def test_a_clock_that_disagrees_with_its_period_is_caught(self):
        broken = json.loads(json.dumps(LIVE))
        broken["expected"]["engine"]["checkpoints"][2]["elapsed"] += 7
        assert any("clock" in v for v in live_violations(broken))


class TestForecastInvariants:
    def test_the_stored_vectors_keep_them(self):
        assert forecast_violations(FORECAST) == []

    def test_a_probability_out_of_range_is_caught(self):
        broken = json.loads(json.dumps(FORECAST))
        broken["competitions"][0]["headline"][0]["p"] = 1.0
        assert any("probability" in v for v in forecast_violations(broken))

    def test_the_other_side_of_the_same_match_is_the_complement(self):
        def case(own, rival, court, p):
            return {"own": own, "rival": rival, "court": court, "gender": "F", "pace": 70.0, "p": p}

        def doc(p_other):
            return {"competitions": [{"league": "feb", "headline": [case("A", "B", "own", 0.7), case("B", "A", "rival", p_other)]}]}

        assert forecast_violations(doc(0.3)) == []
        assert any("complement" in v for v in forecast_violations(doc(0.4)))

    def test_the_home_court_helps_the_team_that_has_it(self):
        broken = json.loads(json.dumps(FORECAST))
        group = [c for c in broken["competitions"][0]["headline"] if (c["own"], c["rival"], c["gender"], c["pace"]) == ("101", "102", "F", 70.0)]
        own = next(c for c in group if c["court"] == "own")
        own["p"] = next(c for c in group if c["court"] == "rival")["p"] - 0.01           # with the court it is worth less than without it
        assert any("home court" in v for v in forecast_violations(broken))

def test_each_file_of_the_generators_with_invariants_has_them_registered():
    assert set(INVARIANTS) == {"vectors.json", "forecast.json"}
