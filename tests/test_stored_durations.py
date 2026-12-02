"""The stored durations of the tests are refreshed from a real run of the CI (#1150): ``scripts/stored_durations.py`` says how the shares would be balanced with a file of durations (the same greedy of
``pytest-split`` ``least_duration``) and merges the durations of a run into ``.test_durations`` without losing the modules that run did not measure. Over the REAL stored durations of the suite."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from stored_durations import balance, imbalance, merge, report  # noqa: E402

STORED = json.loads((ROOT / ".test_durations").read_text(encoding="utf-8"))


def test_the_shares_hold_every_test_once_and_their_total_is_the_total_of_the_suite():
    shares = balance(STORED, 4)
    assert len(shares) == 4
    names = [name for share in shares for name in share["tests"]]
    assert sorted(names) == sorted(STORED) and len(set(names)) == len(names)
    assert sum(share["seconds"] for share in shares) == pytest.approx(sum(STORED.values()))


def test_the_greedy_gives_the_next_test_to_the_lightest_share_so_the_real_suite_is_balanced_on_paper():
    shares = balance(STORED, 4)
    assert imbalance(shares) < 0.01                                  # 4 x ~1,240 s: it is the real runs that differ from the paper (#1150)


def test_a_test_longer_than_a_share_cannot_be_balanced_and_is_said():
    shares = balance({"tests/test_a.py::slow": 100.0, "tests/test_a.py::a": 1.0, "tests/test_b.py::b": 1.0, "tests/test_c.py::c": 1.0}, 4)
    assert sorted(round(s["seconds"]) for s in shares) == [1, 1, 1, 100]
    assert imbalance(shares) > 1.0                                    # the longest share is 4 times the mean


def test_the_imbalance_is_the_gap_between_the_longest_and_the_shortest_over_the_mean():
    assert imbalance([{"seconds": 90.0}, {"seconds": 110.0}]) == pytest.approx(0.2)
    assert imbalance([{"seconds": 0.0}, {"seconds": 0.0}]) == 0.0


class TestMerge:
    old = {"tests/test_a.py::x": 1.0, "tests/test_a.py::y": 2.0, "tests/test_b.py::z": 3.0, "tests/test_gone.py::w": 9.0}

    def test_a_measured_test_takes_the_new_duration_and_a_module_that_was_not_run_keeps_the_old_ones(self):
        merged = merge(self.old, {"tests/test_a.py::x": 5.0, "tests/test_a.py::y": 6.0}, existing={"test_a.py", "test_b.py"})
        assert merged["tests/test_a.py::x"] == 5.0 and merged["tests/test_a.py::y"] == 6.0 and merged["tests/test_b.py::z"] == 3.0

    def test_a_module_that_no_longer_exists_is_dropped_and_a_new_one_is_added(self):
        merged = merge(self.old, {"tests/test_a.py::x": 5.0, "tests/test_new.py::n": 4.0}, existing={"test_a.py", "test_b.py", "test_new.py"})
        assert "tests/test_gone.py::w" not in merged and merged["tests/test_new.py::n"] == 4.0

    def test_a_test_of_a_measured_module_that_was_not_there_is_removed(self):
        merged = merge(self.old, {"tests/test_a.py::x": 5.0}, existing={"test_a.py", "test_b.py"})
        assert "tests/test_a.py::y" not in merged                      # the module ran and the test did not: it was deleted or renamed


def test_the_report_is_markdown_with_a_row_per_share_and_the_longest_tests():
    text = report(STORED, 4, top=3)
    assert text.count("| Share ") + text.count("| ") > 4 and "## Shares" in text and "## Longest tests" in text
    assert STORED and max(STORED, key=STORED.get).split("::")[0] in text
    assert "imbalance" in text.lower() and "nan" not in text.lower()
