"""The CI of a pull request has to be fast (issue #741): a backend run of 12-15 minutes made every integration wait for it.

These guards fix the cheap measures of the first step: a newer push cancels the run of the previous commit of the same pull request (never a run of ``main``, whose deploy waits for
it), the slowest tests are reported on every run and the tests of a module are no longer pinned to one worker.

Step 2: the suite is split into SHARES that run as parallel jobs (``pytest-split`` with the stored durations of ``.test_durations``); a final job keeps the name ``Backend (pytest)`` that the ruleset
of ``main`` requires, passes only if every share passed, and on ``main`` combines the coverage of the shares and applies the gate (82 %).
"""
from pathlib import Path

import sys

import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from store_missing_durations import coverage_message, missing_modules  # noqa: E402

CI = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
SHARD = CI["jobs"]["backend-shard"]
PYTEST_STEPS = [s for s in SHARD["steps"] if "python -m pytest" in s.get("run", "")]


def test_a_newer_push_to_a_pull_request_cancels_the_previous_run_but_never_a_run_of_main():
    concurrency = CI["concurrency"]
    assert "github.ref" in concurrency["group"]
    assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"


def test_the_two_pytest_commands_report_the_slowest_tests():
    assert len(PYTEST_STEPS) == 2                       # pull requests (no coverage) and main (coverage gate)
    for step in PYTEST_STEPS:
        assert "--durations=30" in step["run"] and "--durations-min=1" in step["run"]


def test_the_tests_are_spread_by_stealing_work_not_pinned_to_a_worker_by_module():
    for step in PYTEST_STEPS:
        assert "--dist worksteal" in step["run"] and "loadscope" not in step["run"]


ROOT = WORKFLOWS.parent.parent
JOBS = CI["jobs"]
SHARES = 4


def test_the_ruleset_checks_still_exist_by_name():
    names = {job["name"] for job in JOBS.values()}
    assert {"Backend (pytest)", "Frontend (vitest + type-check)"} <= names                # required by the ruleset of main: renaming them leaves every pull request waiting forever


def test_the_suite_runs_in_parallel_shares_and_every_share_asks_for_its_own_group():
    assert SHARD["strategy"]["matrix"]["group"] == list(range(1, SHARES + 1)) and SHARD["strategy"]["fail-fast"] is False
    for step in PYTEST_STEPS:
        assert f"--splits {SHARES}" in step["run"] and "--group ${{ matrix.group }}" in step["run"] and "--durations-path .test_durations" in step["run"] and "--splitting-algorithm least_duration" in step["run"]    # the default chunks are contiguous: the heavy modules would pile up in one share


def test_the_stored_durations_cover_the_modules_of_the_suite():
    modules = {path.name for path in (ROOT / "tests").glob("test_*.py")}
    missing = missing_modules(ROOT)
    covered = 1 - len(missing) / len(modules)
    assert covered >= 0.95, coverage_message(missing, covered)      # the message names the modules and the command that calibrates only them (#866)


def test_the_gate_job_keeps_the_required_name_and_fails_if_a_share_fails():
    gate = JOBS["test-backend"]
    assert gate["name"] == "Backend (pytest)" and set(gate["needs"]) == {"changes", "backend-shard"} and "always()" in gate["if"]
    check = next(s for s in gate["steps"] if "needs.backend-shard.result" in s.get("run", ""))
    assert "success" in check["run"] and "exit 1" in check["run"]                         # a skipped or cancelled share must not count as a pass
    assert "docs_only != 'true'" in check["if"]                                            # ...except when the shares were skipped on purpose: a documentation-only pull request


def test_the_coverage_of_the_shares_is_combined_and_gated_only_when_it_is_measured():
    steps = SHARD["steps"]
    measured = [s for s in steps if "--cov=src" in s.get("run", "")]
    unmeasured = [s for s in steps if "python -m pytest" in s.get("run", "") and "--cov" not in s["run"]]
    assert len(measured) == 1 and len(unmeasured) == 1
    assert measured[0]["env"]["COVERAGE_FILE"] == ".coverage.share${{ matrix.group }}" and "--cov-fail-under" not in measured[0]["run"]   # one share cannot meet the gate alone
    upload = next(s for s in steps if "upload-artifact" in str(s.get("uses", "")))
    assert upload["with"]["include-hidden-files"] is True and upload["with"]["name"] == "coverage-${{ matrix.group }}"
    report = next(s for s in JOBS["test-backend"]["steps"] if "coverage report" in s.get("run", ""))
    assert "coverage combine" in report["run"] and "--fail-under=82" in report["run"]


def test_a_manual_run_can_check_the_coverage_path_before_it_reaches_main():
    assert "workflow_dispatch" in CI[True]


def test_the_split_tool_is_a_dev_dependency():
    assert "pytest-split" in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")


# ── #1152: what a pull request changes decides what runs; nothing is built twice; the browsers of Playwright are cached ──────────────────────────────────────────────────────────────────────────
DOCS_SKIPPED = ("backend-shard", "test-frontend", "e2e-web", "e2e-talent")
BUILDS = ("npm run build", "npm run build:market", "npm run build:talent")


def _runs(job):
    return [step.get("run", "") for step in JOBS[job]["steps"]]


def test_a_job_tells_what_the_pull_request_changes_from_the_whole_history_of_its_branch():
    changes = JOBS["changes"]
    assert changes["name"] == "Which parts changed" and "docs_only" in changes["outputs"]
    assert any(s.get("with", {}).get("fetch-depth") == 0 for s in changes["steps"])
    scope = next(s for s in changes["steps"] if "ci_scope.py" in s.get("run", ""))
    assert "pull_request" in scope["if"] and "--base origin/${{ github.base_ref }}" in scope["run"] and "$GITHUB_OUTPUT" in scope["run"]


def test_a_documentation_only_pull_request_skips_the_shares_and_the_browsers_but_not_the_required_check():
    for name in DOCS_SKIPPED:
        assert "changes" in JOBS[name]["needs"] if isinstance(JOBS[name].get("needs"), list) else JOBS[name].get("needs") == "changes"
        assert "docs_only != 'true'" in JOBS[name]["if"]
    gate = JOBS["test-backend"]
    assert "docs_only != 'true'" in gate["if"] or "always()" in gate["if"]                  # the check always reports: the ruleset waits for it
    docs = next(s for s in gate["steps"] if "ci_scope.py --docs-tests" in s.get("run", ""))
    assert "docs_only == 'true'" in docs["if"] and "pytest" in docs["run"]                 # in place of the suite, the tests that read the documentation


def test_the_jobs_that_never_depended_on_the_change_still_run_on_every_pull_request():
    for name in ("red-proof", "duplicate-code"):
        assert "changes" not in str(JOBS[name].get("needs", "")) and "docs_only" not in str(JOBS[name].get("if", ""))


def test_the_frontend_job_does_not_build_what_the_browser_jobs_build_and_test_anyway():
    assert not any(any(run.strip().startswith(build) for build in BUILDS) for run in _runs("test-frontend"))      # a broken build fails e2e-web or e2e-talent, which need it
    assert "npm run build" in " ".join(_runs("e2e-web")) and "npm run build:talent" in " ".join(_runs("e2e-talent"))


def test_the_browsers_of_playwright_are_cached_by_the_version_of_the_lock_and_installed_only_without_the_cache():
    for name in ("e2e-web", "e2e-talent"):
        steps = JOBS[name]["steps"]
        cache = next(s for s in steps if "actions/cache" in str(s.get("uses", "")) and s["with"]["path"] == "~/.cache/ms-playwright")
        assert "hashFiles('frontend/package-lock.json')" in cache["with"]["key"] and cache["id"]
        browser = next(s for s in steps if "playwright install --with-deps chromium" in s.get("run", ""))
        assert f"steps.{cache['id']}.outputs.cache-hit != 'true'" in browser["if"]
        deps = next(s for s in steps if "playwright install-deps chromium" in s.get("run", ""))            # the system libraries are not in the cache: they are always installed
        assert f"steps.{cache['id']}.outputs.cache-hit == 'true'" in deps["if"]
        assert steps.index(cache) < steps.index(browser)
