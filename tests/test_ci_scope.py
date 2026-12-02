"""What a pull request changes decides what the CI runs (``scripts/ci_scope.py``, #1152): a pull request that touches only documentation (``docs/`` and the markdown files of the root) does not need
the four shares of the suite or the two browsers, but it does need the tests that read the documentation (``test_docs_consistency``, the guards that look for words that must not be in it…).
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ci_scope import docs_only, docs_tests  # noqa: E402


@pytest.mark.parametrize("files", [["docs/ARCHITECTURE.md"], ["CLAUDE.md", "README.md"], ["docs/evaluaciones/2026-12-02_x.md", "docs/DECISIONS.md", "CLAUDE.md"], ["docs/diagram.png"]])
def test_only_documentation_changes_skip_the_heavy_jobs(files):
    assert docs_only(files) is True


@pytest.mark.parametrize("files", [
    ["src/stats/formulas.py"], ["docs/ARCHITECTURE.md", "src/live_core/clock.py"], ["frontend/src/App.tsx", "docs/UI.md"], [".github/workflows/ci.yml"], ["config/formulas.json", "docs/DATA_FORMATS.md"],
    ["frontend/README.md"], ["tests/test_docs_consistency.py"], ["requirements.txt"],
])
def test_anything_else_runs_everything(files):
    assert docs_only(files) is False


def test_no_changed_file_is_not_a_docs_pull_request():
    assert docs_only([]) is False                    # nothing known (a push, a manual run): everything runs


def test_the_tests_that_read_the_documentation_are_found_in_the_suite():
    tests = docs_tests(ROOT)
    assert "tests/test_docs_consistency.py" in tests and "tests/test_no_render.py" in tests
    assert all(path.startswith("tests/test_") and path.endswith(".py") and (ROOT / path).is_file() for path in tests)
    assert 5 < len(tests) < 60                       # a part of the suite, not all of it and not none


def test_a_test_that_does_not_read_documentation_is_not_one_of_them():
    assert "tests/test_game_possessions.py" not in docs_tests(ROOT)


def test_the_command_line_prints_what_the_workflow_writes_to_its_output(tmp_path):
    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "ci_scope.py"), *args], capture_output=True, text=True, cwd=ROOT, check=True).stdout.strip()

    assert run("--files", "docs/DECISIONS.md", "CLAUDE.md") == "docs_only=true"
    assert run("--files", "src/a.py", "docs/b.md") == "docs_only=false"
    assert run("--docs-tests").startswith("tests/test_")
