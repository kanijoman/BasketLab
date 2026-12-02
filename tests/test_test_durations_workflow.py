"""The scheduled workflow that measures the durations of the tests on a real runner (#1150): the whole suite once a week (and by hand), its durations as an artifact and the balance of the shares in the
summary of the run. ``scripts/stored_durations.py refresh`` brings them to ``.test_durations``."""
from pathlib import Path

import yaml

import stored_durations_import  # noqa: F401  (puts scripts/ on the path)

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "test-durations.yml").read_text(encoding="utf-8"))
JOB = WORKFLOW["jobs"]["durations"]
STEPS = JOB["steps"]


def test_it_runs_once_a_week_on_main_and_by_hand_and_never_on_a_pull_request():
    triggers = WORKFLOW[True]
    assert set(triggers) == {"schedule", "workflow_dispatch"}
    assert len(triggers["schedule"]) == 1 and triggers["schedule"][0]["cron"].split()[4] in ("0", "1", "2", "3", "4", "5", "6")      # a day of the week, once


def test_it_runs_the_whole_suite_with_the_workers_of_the_runner_and_stores_the_durations_in_a_new_file():
    run = next(s for s in STEPS if "--store-durations" in s.get("run", ""))
    assert "tests/" in run["run"] and "-n auto" in run["run"] and "--durations-path durations.json" in run["run"] and ".test_durations" not in run["run"]     # not merged into the stored ones: it is a fresh measure
    assert "--override-ini='addopts='" in run["run"] and run["env"]["ENVIRONMENT"] == "development"
    assert "--splits" not in run["run"]                       # one job, the whole suite: the shares are the thing being calibrated


def test_the_balance_of_the_shares_goes_to_the_summary_and_the_durations_are_kept_as_an_artifact_for_three_months():
    summary = next(s for s in STEPS if "stored_durations.py report" in s.get("run", ""))
    assert "$GITHUB_STEP_SUMMARY" in summary["run"] and summary.get("if") == "${{ !cancelled() }}"
    upload = next(s for s in STEPS if "upload-artifact" in str(s.get("uses", "")))
    assert upload["with"]["name"] == "test-durations" and upload["with"]["path"] == "durations.json" and upload["with"]["retention-days"] == 90
    assert upload.get("if") == "${{ !cancelled() }}"


def test_the_job_has_a_time_limit_and_does_not_overlap_with_itself():
    assert JOB["timeout-minutes"] >= 20
    assert WORKFLOW["concurrency"]["cancel-in-progress"] is False


def test_the_artifact_name_and_the_workflow_name_are_the_ones_the_refresh_downloads():
    import stored_durations

    assert stored_durations.WORKFLOW == "test-durations.yml" and stored_durations.ARTIFACT == "test-durations"
