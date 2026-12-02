"""Every GitHub Actions workflow must be valid YAML (an unquoted ': ' in a step name broke
live-vectors.yml: "mapping values are not allowed here")."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_is_valid_yaml_with_jobs(path):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and data.get("jobs"), f"{path.name} has no jobs"
    for name, job in data["jobs"].items():
        assert "runs-on" in job, f"{path.name}: job {name} has no runs-on"
        for step in job.get("steps", []):
            assert "uses" in step or "run" in step, f"{path.name}: step without uses/run: {step}"


def test_workflows_were_found():
    assert len(WORKFLOWS) >= 3


def _steps(workflow: str):
    data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return [s for job in data["jobs"].values() for s in job.get("steps", [])]


def _steps_of_job(workflow: str, job: str):
    data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return data["jobs"][job].get("steps", [])


class TestLiveAndroidReleases:
    def _text(self):
        return (ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8")

    def test_versioned_release_is_a_prerelease_so_it_is_never_the_repo_latest(self):
        """make_latest:false is not enough (GitHub falls back to the newest release);
        a prerelease is never considered "latest"."""
        steps = [s for s in _steps("live-android.yml") if "softprops" in str(s.get("uses", ""))]
        assert steps and steps[0]["with"]["prerelease"] in (True, "true")

    def test_a_stable_moving_release_serves_the_newest_apk(self):
        text = self._text()
        assert "live-android-latest" in text and "basketlab-live.apk" in text
        assert "--prerelease" in text


class TestFebCanaryWorkflow:
    def _data(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "feb-canary.yml").read_text(encoding="utf-8"))

    def test_runs_daily_and_on_demand(self):
        on = self._data()[True]  # PyYAML parses the bare key `on` as boolean True
        assert on["schedule"][0]["cron"] and "workflow_dispatch" in on

    def test_drift_opens_one_labelled_issue_not_one_per_run(self):
        text = (ROOT / ".github" / "workflows" / "feb-canary.yml").read_text(encoding="utf-8")
        assert "--label canary" in text and "gh issue comment" in text and "gh issue create" in text
        assert "github.event_name != 'pull_request'" in text

    def test_unreachable_feb_is_retried_and_does_not_open_a_drift_issue(self):
        text = (ROOT / ".github" / "workflows" / "feb-canary.yml").read_text(encoding="utf-8")
        assert "for attempt in 1 2 3" in text
        assert "outputs.code == '1'" in text  # only drift (1) creates an issue, not "unreachable" (2)

    def test_needs_only_the_scraper_dependencies(self):
        text = (ROOT / ".github" / "workflows" / "feb-canary.yml").read_text(encoding="utf-8")
        assert "requests beautifulsoup4 cachetools tenacity" in text and "requirements.txt" not in text



class TestFebRecorderWorkflow:
    def _path(self):
        return ROOT / ".github" / "workflows" / "feb-record.yml"

    def _data(self):
        return yaml.safe_load(self._path().read_text(encoding="utf-8"))

    def test_a_cheap_planner_runs_every_few_minutes_and_on_demand(self):
        on = self._data()[True]
        assert on["schedule"][0]["cron"].startswith("*/15") and "workflow_dispatch" in on
        assert {"codes", "teams", "competition"} <= set(on["workflow_dispatch"]["inputs"])
        assert "pull_request" in on  # the planner is exercised on PRs

    def test_recorder_jobs_come_from_the_plan_matrix_one_per_match(self):
        job = self._data()["jobs"]["record"]
        assert job["needs"] == "plan" and "fromJSON(needs.plan.outputs.matrix)" in job["strategy"]["matrix"]
        assert job["strategy"]["fail-fast"] is False

    def test_each_match_is_recorded_once_even_if_triggered_twice(self):
        job = self._data()["jobs"]["record"]
        assert "matrix.code" in job["concurrency"]["group"] and job["concurrency"]["cancel-in-progress"] is False
        record = next(s for s in job["steps"] if s.get("name") == "Record")
        assert "--skip-if-finished" in record["run"]

    def test_the_recording_and_report_are_uploaded_even_if_the_recorder_fails(self):
        steps = self._data()["jobs"]["record"]["steps"]
        upload = next(s for s in steps if "upload-artifact" in str(s.get("uses", "")))
        assert upload["if"] == "always()" and upload["with"]["retention-days"] >= 30
        assert next(s for s in steps if s.get("name") == "Report")["if"] == "always()"

    def test_each_match_snapshots_its_own_calendar(self):
        steps = self._data()["jobs"]["record"]["steps"]
        record = next(s for s in steps if s.get("name") == "Record")
        assert record["env"]["CALENDAR"] == "${{ matrix.calendar }}" and "--calendar" in record["run"]

    def test_the_job_is_long_enough_for_a_whole_match(self):
        assert self._data()["jobs"]["record"]["timeout-minutes"] >= 240

    def test_only_the_scraper_dependencies_are_installed(self):
        assert "requests beautifulsoup4 cachetools tenacity" in self._path().read_text(encoding="utf-8")


class TestRecorderWorkflowBudget:
    """Issue #205: the record job sleeps until kick-off, so wait + recording must fit in the job timeout."""

    @staticmethod
    def _workflow():
        return yaml.safe_load((ROOT / ".github" / "workflows" / "feb-record.yml").read_text(encoding="utf-8"))

    def test_the_job_timeout_covers_the_planner_window_plus_the_longest_recording(self):
        import re

        from src.live_prep.recorder import PLAN_BEFORE

        job = self._workflow()["jobs"]["record"]
        record_step = next(s for s in job["steps"] if s.get("name") == "Record")
        max_minutes = int(re.search(r"--max-minutes\s+(\d+)", record_step["run"]).group(1))
        wait = PLAN_BEFORE.total_seconds() / 60
        assert job["timeout-minutes"] >= wait + max_minutes + 3  # + set-up
        assert job["timeout-minutes"] <= 360  # GitHub-hosted runners stop at 6 h

    def test_the_planner_also_runs_after_each_archive_refresh(self):
        triggers = self._workflow()[True]  # YAML reads the key `on` as True
        assert triggers["workflow_run"]["workflows"] == ["Archive refresh"]
        assert "completed" in triggers["workflow_run"]["types"]
        assert "schedule" in triggers and "workflow_dispatch" in triggers
        assert triggers["workflow_run"]["workflows"] == ["Archive refresh"]       # the schedule alone is unreliable: it also plans after each archive refresh (13:30 UTC covers a 17:00 match)


class TestRuleEvaluation:
    """The rule evaluator workflow (issue #238) runs by hand, reads the restored archive and always uploads its report."""

    def _data(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "rule-evaluation.yml").read_text(encoding="utf-8"))

    def test_it_runs_only_by_hand_and_asks_for_the_collection(self):
        on = self._data()[True]
        assert list(on) == ["workflow_dispatch"]
        inputs = on["workflow_dispatch"]["inputs"]
        assert inputs["collection"]["required"] is True and {"team", "min_prior_games"} <= set(inputs)

    def test_inputs_reach_the_command_through_the_environment_not_the_script_text(self):
        step = next(s for s in _steps("rule-evaluation.yml") if s.get("name") == "Evaluate")
        assert "${{" not in step["run"], "an input interpolated into the script would allow command injection"
        assert step["env"]["COLLECTION"] == "${{ inputs.collection }}"
        assert step["env"]["MONGODB_CONNECTION_STRING"] == "${{ env.EPHEMERAL_MONGO }}"   # the restored archive, never Atlas

    def test_the_committed_recordings_replace_the_simulated_feed_of_their_match(self):
        step = next(s for s in _steps("rule-evaluation.yml") if s.get("name") == "Evaluate")
        assert "tests/recordings/*.rec.json.gz" in step["run"] and "--recording" in step["run"]

    def test_the_report_is_uploaded_even_if_the_evaluation_fails(self):
        upload = next(s for s in _steps("rule-evaluation.yml") if "upload-artifact" in str(s.get("uses", "")))
        assert upload["if"] == "${{ !cancelled() }}" and upload["with"]["path"] == "rule-evaluation/"


ANDROID_ACTION = ROOT / ".github" / "actions" / "android-build" / "action.yml"


def _action_steps():
    return yaml.safe_load(ANDROID_ACTION.read_text(encoding="utf-8"))["runs"]["steps"]


def _action_step(name):
    return next(s for s in _action_steps() if s.get("name", "").startswith(name))



class TestAppVersionAndUpdate:
    """Issues #226 and #227: the app knows its version and finds out about a newer APK through latest.json."""

    def _steps(self):
        data = yaml.safe_load((ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8"))
        return data["jobs"]["apk"]["steps"]

    def _step(self, name):
        return next(s for s in self._steps() if s.get("name", "").startswith(name))

    def test_the_version_is_fixed_before_the_web_build_so_the_web_build_carries_it(self):
        names = [s.get("name", "") for s in _action_steps()]
        assert names.index("Version") < next(i for i, n in enumerate(names) if n.startswith("Build the web app"))
        run = _action_step("Version")["run"]
        for variable in ("APP_VERSION_NAME", "APP_VERSION_CODE", "VITE_APP_VERSION", "VITE_APP_BUILD", "VITE_BUILT_AT"):
            assert variable in run

    def test_the_build_number_is_the_workflow_run_number_which_only_grows(self):
        assert "github.run_number" in _action_step("Version")["run"]

    def test_latest_json_says_what_the_app_needs_to_compare_and_to_download(self):
        run = self._step("Name the APK")["run"]
        for field in ("version:", "versionCode:", "apk:", "built_at:", "dist-apk/latest.json"):
            assert field in run
        assert "releases/download/live-android-latest/basketlab-live.apk" in run

    def test_the_fixed_latest_release_publishes_latest_json_next_to_the_apk(self):
        run = self._step("Update the stable")["run"]
        assert "dist-apk/basketlab-live.apk dist-apk/latest.json" in run

    def test_the_app_reads_latest_json_from_the_url_this_workflow_publishes(self):
        source = (ROOT / "apps" / "live-android" / "src" / "about" / "update.ts").read_text(encoding="utf-8")
        assert "releases/download/live-android-latest/latest.json" in source


class TestWeeklyAndroidRelease:
    """Issue #279: every Friday morning the app is published with everything integrated since the last release."""

    def _data(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "live-android-release.yml").read_text(encoding="utf-8"))

    def _steps(self):
        return self._data()["jobs"]["release"]["steps"]

    def _step(self, name):
        return next(s for s in self._steps() if s.get("name", "").startswith(name))

    def test_it_runs_on_friday_morning_and_by_hand(self):
        on = self._data()[True]
        assert on["schedule"] == [{"cron": "0 7 * * 5"}]          # 09:00 in Madrid in summer time, 08:00 in winter
        inputs = on["workflow_dispatch"]["inputs"]
        assert inputs["version"]["required"] is False and inputs["force"]["type"] == "boolean"

    def test_it_may_start_other_workflows_and_ask_for_generated_notes(self):
        """Regression: the generate-notes API answers 403 (Resource not accessible by integration) with
        ``contents: read``; it needs ``contents: write`` even though it creates nothing. The workflow itself
        never pushes, tags or releases (live-android.yml does)."""
        assert self._data()["permissions"] == {"contents": "write", "actions": "write"}
        script = "\n".join(s.get("run", "") for s in self._steps())
        assert "git push" not in script and "gh release create" not in script

    def test_two_runs_never_overlap(self):
        concurrency = self._data()["concurrency"]
        assert concurrency["group"] == "live-android-release" and concurrency["cancel-in-progress"] is False

    def test_it_sees_every_tag_and_the_history_since_the_last_release(self):
        checkout = next(s for s in self._steps() if "actions/checkout" in str(s.get("uses", "")))
        assert checkout["with"]["fetch-depth"] == 0

    def test_the_decision_comes_from_the_tested_script_and_inputs_reach_it_through_the_environment(self):
        step = self._step("Decide")
        assert "scripts/live_android_release.py" in step["run"] and "${{" not in step["run"]
        assert step["env"]["FORCED_VERSION"] == "${{ inputs.version }}"

    def test_it_only_publishes_when_the_script_says_so(self):
        assert self._step("Release notes")["if"] == "steps.decide.outputs.release == 'true'"
        assert "steps.decide.outputs.release == 'true'" in self._step("Publish")["if"]

    def test_a_dry_run_shows_the_decision_and_the_notes_but_publishes_nothing(self):
        assert self._data()[True]["workflow_dispatch"]["inputs"]["dry_run"]["type"] == "boolean"
        assert "inputs.dry_run" in self._step("Publish")["if"]
        preview = self._step("Preview")
        assert "inputs.dry_run" in preview["if"] and "GITHUB_STEP_SUMMARY" in preview["run"] and "${{" not in preview["run"]
        assert "gh workflow run" not in preview["run"]

    def test_the_build_is_started_with_the_version_and_the_notes_as_inputs_of_the_android_workflow(self):
        run = self._step("Publish")["run"]
        assert "gh workflow run live-android.yml" in run
        for name in ("version=", "notes=", "release_body="):
            assert name in run

    def test_the_run_summary_says_what_was_decided(self):
        assert "GITHUB_STEP_SUMMARY" in self._step("Decide")["run"]


class TestAndroidWorkflowManualRelease:
    """Issue #279: a tag created with GITHUB_TOKEN does not start other workflows, so the weekly workflow dispatches this one."""

    def _data(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8"))

    def _steps(self):
        return self._data()["jobs"]["apk"]["steps"]

    def _step(self, name):
        return next(s for s in self._steps() if s.get("name", "").startswith(name))

    def test_it_can_be_started_by_hand_or_by_the_weekly_workflow_with_a_version(self):
        inputs = self._data()[True]["workflow_dispatch"]["inputs"]
        assert inputs["version"]["required"] is True
        assert {"notes", "release_body"} <= set(inputs)
        assert "tags" in self._data()[True]["push"], "pushing a tag by hand keeps working"

    def test_the_version_comes_from_the_input_only_on_main_and_only_if_it_looks_like_a_version(self):
        step = _action_step("Version")
        assert step["env"]["DISPATCH_VERSION"] == "${{ inputs.dispatch-version }}"
        assert next(s for s in self._steps() if "android-build" in str(s.get("uses", "")))["with"]["dispatch-version"] == "${{ inputs.version }}"
        assert "${{ inputs" not in step["run"], "inputs must not be pasted into the script"
        assert "refs/heads/main" in step["run"] and "[0-9]+" in step["run"]

    def test_the_build_number_still_comes_from_the_run_number_of_this_workflow_so_it_only_grows(self):
        """A lower versionCode than the installed one would make Android refuse the update."""
        assert "github.run_number" in _action_step("Version")["run"]

    def test_both_releases_are_published_for_a_tag_and_for_a_manual_run(self):
        for name in ("Publish a GitHub Release", "Update the stable"):
            condition = self._step(name)["if"]
            assert "refs/tags/live-android-v" in condition and "workflow_dispatch" in condition

    def test_a_manual_run_creates_the_tag_at_the_commit_that_was_built(self):
        with_ = self._step("Publish a GitHub Release")["with"]
        assert "live-android-v{0}" in with_["tag_name"] and "inputs.version" in with_["tag_name"]
        assert with_["target_commitish"] == "${{ github.sha }}" and with_["prerelease"] is True
        assert "inputs.release_body" in with_["body"]

    def test_the_notes_of_the_update_notice_come_from_the_environment(self):
        step = self._step("Name the APK")
        assert step["env"]["NOTES"] == "${{ inputs.notes }}"
        assert "${{ inputs" not in step["run"] and "$NOTES" in step["run"]


class TestAndroidBuildAction:
    """Issue #831: what the APK and the Play bundle share lives in ONE composite action (the same DRY criterion as #452)."""

    def _job(self, name="apk"):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8"))["jobs"][name]

    def test_the_action_does_the_common_work_in_order_and_takes_the_gradle_task_as_input(self):
        action = yaml.safe_load(ANDROID_ACTION.read_text(encoding="utf-8"))
        assert {"gradle-task", "dispatch-version", "distribution", "keystore-base64", "keystore-password", "key-alias", "key-password"} <= set(action["inputs"])
        assert action["inputs"]["gradle-task"]["required"] is True
        names = [s.get("name", "") for s in _action_steps()]
        order = ["Version", "Build the web app", "Signing key"]
        assert [o for n in names for o in order if n.startswith(o)] == order and names[-1].startswith("Gradle")
        uses = " ".join(str(s.get("uses", "")) for s in _action_steps())
        assert "setup-node" in uses and "setup-java" in uses and "setup-gradle" in uses
        assert "signing-mode" in action["outputs"]

    def test_the_gradle_task_and_the_secrets_travel_through_the_environment_not_pasted_into_the_script(self):
        gradle = _action_step("Gradle")
        assert gradle["env"]["GRADLE_TASK"] == "${{ inputs.gradle-task }}" and "${{ inputs" not in gradle["run"] and '"$GRADLE_TASK"' in gradle["run"]
        assert "${{ secrets" not in ANDROID_ACTION.read_text(encoding="utf-8"), "a composite action cannot read secrets: the caller passes them"
        assert all(s["shell"] == "bash" for s in _action_steps() if "run" in s), "a composite step needs its shell"

    def test_a_distribution_input_sets_the_flag_of_the_web_build_before_it_is_built(self):
        names = [s.get("name", "") for s in _action_steps()]
        assert names.index("Distribution") < next(i for i, n in enumerate(names) if n.startswith("Build the web app"))
        assert "VITE_DISTRIBUTION" in _action_step("Distribution")["run"]

    def test_the_apk_job_uses_the_action_and_no_longer_repeats_the_build_steps(self):
        job = self._job()
        build = next(s for s in job["steps"] if "android-build" in str(s.get("uses", "")))
        assert build["uses"] == "./.github/actions/android-build" and build["with"]["gradle-task"] == "assembleRelease"
        assert build["with"]["keystore-base64"] == "${{ secrets.ANDROID_KEYSTORE_BASE64 }}" and build["id"] == "build"
        repeated = [s for s in job["steps"] if any(k in str(s.get("uses", "")) for k in ("setup-java", "setup-gradle", "setup-node")) or s.get("name") in ("Version", "Signing key")]
        assert repeated == []

    def test_the_release_says_how_the_apk_was_signed_from_the_output_of_the_action(self):
        job = self._job()
        text = yaml.safe_dump(job)
        assert "steps.build.outputs.signing-mode" in text and "steps.signing.outputs.mode" not in text


class TestPlayBundleJob:
    """Issue #832: the workflow also builds the .aab that Google Play asks for, with the key of the APK, and attaches it to the release of the version (never to the fixed APK link)."""

    PUBLISHING = ("refs/tags/live-android-v", "workflow_dispatch")

    def _workflow(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8"))

    def _job(self, name="aab"):
        return self._workflow()["jobs"][name]

    def _step(self, name, job="aab"):
        return next(s for s in self._job(job)["steps"] if s.get("name", "").startswith(name))

    def test_it_builds_the_bundle_with_the_shared_action_and_the_play_flag_after_the_web_checks(self):
        job = self._job()
        build = next(s for s in job["steps"] if "android-build" in str(s.get("uses", "")))
        assert job["needs"] == ["web", "scope"] and "needs.scope.outputs.android == 'true'" in job["if"], "it compiles and validates on a pull request that touches the native part (#1151), not on every one"
        assert build["with"]["gradle-task"] == "bundleRelease" and build["with"]["distribution"] == "play" and build["id"] == "build"
        assert build["with"]["keystore-base64"] == "${{ secrets.ANDROID_KEYSTORE_BASE64 }}" and build["with"]["dispatch-version"] == "${{ inputs.version }}"

    def test_a_run_that_publishes_stops_before_building_if_there_is_no_real_key(self):
        """The throw-away debug key is fine for a pull request and for the APK; Play cannot take a bundle signed with it."""
        step = self._step("Require the release key")
        assert all(p in step["if"] for p in self.PUBLISHING) and step["env"]["KEYSTORE_BASE64"] == "${{ secrets.ANDROID_KEYSTORE_BASE64 }}"
        assert "exit 1" in step["run"] and '-z "$KEYSTORE_BASE64"' in step["run"]
        names = [s.get("name", "") for s in self._job()["steps"]]
        assert names.index(step["name"]) < next(i for i, n in enumerate(names) if "android-build" in str(self._job()["steps"][i].get("uses", "")))
        assert "release-key" in self._step("Name the bundle")["run"]       # and it checks again with what was actually used

    def test_the_bundle_is_validated_with_a_pinned_bundletool_and_its_certificate_is_checked(self):
        validate = self._step("Validate the bundle")["run"]
        assert re.search(r"bundletool-all-\d+\.\d+\.\d+\.jar", validate) and "sha256sum -c" in validate and re.search(r"[0-9a-f]{64}", validate)
        assert "validate --bundle" in validate and "main" not in validate.split("releases/download/")[1].split("/")[0], "a version, never a moving reference"
        cert = self._step("Certificate of the bundle")
        assert "keytool -printcert -jarfile" in cert["run"] and cert["env"]["EXPECTED_SHA256"] == "${{ vars.ANDROID_KEY_SHA256 }}"
        assert "${{ vars" not in cert["run"]

    def test_the_bundle_is_a_file_named_by_version_and_an_artifact(self):
        assert "basketlab-live-${APP_VERSION_NAME}.aab" in self._step("Name the bundle")["run"]
        upload = next(s for s in self._job()["steps"] if "upload-artifact" in str(s.get("uses", "")))
        assert upload["with"]["name"] == "basketlab-live-aab" and upload["with"]["path"].endswith("dist-aab/basketlab-live-*.aab")

    def test_the_bundle_never_goes_to_the_fixed_apk_release(self):
        text = yaml.safe_dump(self._job()) + yaml.safe_dump(self._job("attach-aab"))
        assert "live-android-latest" not in text and "latest.json" not in text and "softprops" not in text

    def test_it_is_attached_to_the_release_of_the_version_once_the_apk_job_created_it(self):
        job = self._job("attach-aab")
        assert set(job["needs"]) == {"apk", "aab"} and job["permissions"]["contents"] == "write"
        assert all(p in job["if"] for p in self.PUBLISHING)
        run = self._step("Attach", "attach-aab")
        assert "gh release upload" in run["run"] and "--clobber" in run["run"] and "$TAG" in run["run"] and "${{ inputs" not in run["run"]
        assert "live-android-v{0}" in run["env"]["TAG"] and "inputs.version" in run["env"]["TAG"] and "github.ref_name" in run["env"]["TAG"]


class TestBackendTestsRunInParallel:
    """The backend tests were the bottleneck of every integration (8 min in one process on a 4-CPU runner).

    They run with pytest-xdist inside each share of the split (``test_ci_speed.py``); the coverage gate (82 %) only on main (or a manual run), so a pull request does not pay the tracing cost.
    ``python -m pytest`` (not the bare command) keeps the repo root on ``sys.path`` for ``from tests.x import y`` in the workers.
    """

    def _test_steps(self):
        steps = _steps_of_job("ci.yml", "backend-shard")
        return [s for s in steps if "pytest" in s.get("run", "")]

    def test_every_pytest_step_is_parallel_and_keeps_the_root_on_the_path(self):
        steps = self._test_steps()
        assert steps, "the backend job must run pytest"
        for step in steps:
            assert "python -m pytest" in step["run"] and "-n auto" in step["run"] and "--dist worksteal" in step["run"], step["name"]

    def test_the_coverage_is_measured_only_on_main_or_a_manual_run_and_everything_else_runs_without_it(self):
        with_cov = [s for s in self._test_steps() if "--cov=src" in s["run"]]
        without = [s for s in self._test_steps() if "--cov" not in s["run"]]
        assert len(with_cov) == 1 and len(without) == 1
        assert with_cov[0]["if"] == "env.WITH_COVERAGE == 'true'"
        assert without[0]["if"] == "env.WITH_COVERAGE != 'true'"

    def test_xdist_is_installed_for_the_job(self):
        assert "pytest-xdist" in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")


class TestRuleEvaluationRoster:
    """Issue #278: the evaluation can ask FEB for the rosters (``roster``) or read a file of the repository (``roster_file``), so the
    illegal-lineup rule is measured. Inputs reach the script only through the environment."""

    def _data(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "rule-evaluation.yml").read_text(encoding="utf-8"))

    def _step(self):
        return next(s for s in _steps("rule-evaluation.yml") if s.get("name") == "Evaluate")

    def test_it_has_the_two_optional_inputs(self):
        inputs = self._data()[True]["workflow_dispatch"]["inputs"]
        assert inputs["roster"]["type"] == "boolean" and inputs["roster"]["required"] is False
        assert inputs["roster_file"]["type"] == "string" and inputs["roster_file"]["required"] is False

    def test_the_inputs_reach_the_script_by_the_environment_and_become_the_flags(self):
        step = self._step()
        assert step["env"]["ROSTER"] == "${{ inputs.roster }}" and step["env"]["ROSTER_FILE"] == "${{ inputs.roster_file }}"
        assert "${{ inputs" not in step["run"]
        assert "--roster-file" in step["run"] and '"$ROSTER_FILE"' in step["run"] and "--roster" in step["run"]


class TestRedProofJob:
    """Issue #542: the tests of a pull request must fail on the source of its base (scripts/red_proof.py). Informative: it never blocks a merge or a deploy."""

    def _job(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))["jobs"]["red-proof"]

    def test_it_runs_only_on_pull_requests_with_the_whole_history(self):
        job = self._job()
        assert job["if"] == "github.event_name == 'pull_request'"
        checkout = next(s for s in job["steps"] if "checkout" in s.get("uses", ""))
        assert checkout["with"]["fetch-depth"] == 0                  # the diff against the base needs it

    def test_it_is_informative_and_no_job_waits_for_it(self):
        data = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
        assert self._job()["continue-on-error"] is True
        assert not [name for name, job in data["jobs"].items() if "red-proof" in job.get("needs", [])]

    def test_it_runs_the_script_against_the_base_branch_of_the_pull_request(self):
        run = " ".join(s.get("run", "") for s in self._job()["steps"])
        assert "scripts/red_proof.py" in run and "origin/${{ github.base_ref }}" in run

    def test_it_installs_only_the_suites_with_new_tests(self):
        """Issue #610: the vitest tests of the web and the app need their `npm ci`; a backend pull request must not wait for it (and the other way round)."""
        steps = self._job()["steps"]
        needs = next(s for s in steps if "--needs" in s.get("run", ""))
        assert needs["id"] == "suites" and '"$GITHUB_OUTPUT"' in needs["run"]
        installs = {s.get("working-directory", "."): s["if"] for s in steps if "npm ci" in s.get("run", "") or "pip install" in s.get("run", "")}
        assert installs == {".": "steps.suites.outputs.python == 'true'",
                            "frontend": "steps.suites.outputs.web == 'true'",
                            "apps/live-android": "steps.suites.outputs.app == 'true'"}
        node = next(s for s in steps if "setup-node" in s.get("uses", ""))
        assert "web" in node["if"] and "app" in node["if"]



class TestDuplicateCodeJob:
    """Issue #452: the duplicate-code baseline is in the summary of every CI run and never blocks anything."""

    def _job(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))["jobs"]["duplicate-code"]

    def test_it_is_informative_and_needs_no_installation(self):
        job = self._job()
        assert job["continue-on-error"] is True
        runs = [s["run"] for s in job["steps"] if "run" in s]
        assert any("scripts/duplicate_code.py" in r for r in runs) and not any("pip install" in r for r in runs)

    def test_no_deploy_waits_for_it(self):
        jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))["jobs"]
        assert all("duplicate-code" not in (j.get("needs") or []) for j in jobs.values())


class TestFbcylRecordWorkflow:
    """Issue #444: the FBCYL recorder waits for the match and records it; its job must fit in what GitHub allows (360 minutes) and a second launch of the same match must queue, not run twice."""

    def _data(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "fbcyl-record.yml").read_text(encoding="utf-8"))

    def test_the_record_job_fits_in_the_hosted_limit_with_its_wait_and_its_recording(self):
        job = self._data()["jobs"]["record"]
        run = next(s["run"] for s in job["steps"] if "fbcyl_recorder record" in s.get("run", ""))
        wait, record = int(run.split("--max-wait-minutes ")[1].split()[0]), int(run.split("--max-minutes ")[1].split()[0])
        assert job["timeout-minutes"] <= 355 and wait + record < job["timeout-minutes"]

    def test_the_same_match_never_records_twice_at_once_and_the_planner_runs_by_schedule_and_by_hand(self):
        data = self._data()
        assert data["jobs"]["record"]["concurrency"]["cancel-in-progress"] is False
        assert "matrix" in data["jobs"]["record"]["concurrency"]["group"]
        triggers = data.get("on") or data[True]
        assert "schedule" in triggers and "workflow_dispatch" in triggers


    def test_match_days_have_their_own_schedule_with_other_minutes_so_a_delayed_cron_still_fires_in_the_window(self):
        """21/11/2026: GitHub fired no planner between 14:22 and 20:38 UTC and the 16:00 match went unrecorded. The planner looks 3 h ahead and the recorder waits up to 175 min, so any
        fire from 3 h before the kick-off works: the days of play (Saturday, Sunday, and Wednesday for the midweek rounds) get extra entries, each at minutes the base one does not use."""
        crons = [c["cron"] for c in (self._data().get("on") or self._data()[True])["schedule"]]
        base = crons[0]
        extra = [c for c in crons[1:] if c.split()[4] != "*"]
        days = {d for c in extra for d in c.split()[4].split(",")}
        assert base.startswith("*/15") and {"0", "3", "6"} <= days
        assert all(not set(c.split()[0].split(",")) & {"0", "15", "30", "45"} for c in extra)


class TestWebVisualCaptures:
    """Issue #197 (U7): the e2e job of the web keeps the captures of the key pages (both themes, three widths) as an artifact, also when everything passes,
    so a change of look can be reviewed in the pull request."""

    def _job(self):
        return yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))["jobs"]["e2e-web"]

    def test_the_captures_are_uploaded_even_when_the_tests_pass(self):
        steps = [s for s in self._job()["steps"] if "upload-artifact" in s.get("uses", "") and s.get("with", {}).get("name") == "web-visual-captures"]
        assert len(steps) == 1
        assert steps[0]["if"] == "always()" and "*.png" in steps[0]["with"]["path"]

    def test_the_failure_report_is_still_uploaded_on_failure_only(self):
        reports = [s for s in self._job()["steps"] if s.get("with", {}).get("name") == "web-e2e-results"]
        assert len(reports) == 1 and reports[0]["if"] == "failure()"


class TestGradleWithoutTheProprietaryCache:
    """``gradle/actions`` v6 moved the build cache to ``gradle-actions-caching``, a proprietary component with its own terms of use (accepted by upgrading).
    The release of the app is weekly, so the cache is not worth those terms: ``setup-gradle`` runs with ``cache-disabled`` and the component is never loaded."""

    def test_every_setup_gradle_step_disables_the_cache(self):
        steps = [s for workflow in (ROOT / ".github" / "workflows").glob("*.yml") for s in _steps(workflow.name) if "gradle/actions/setup-gradle" in str(s.get("uses", ""))]
        steps += [s for action in (ROOT / ".github" / "actions").glob("*/action.yml")      # the composite actions are where the APK and the bundle set Gradle up (#831)
                  for s in yaml.safe_load(action.read_text(encoding="utf-8"))["runs"]["steps"] if "gradle/actions/setup-gradle" in str(s.get("uses", ""))]
        assert steps, "the release workflow of the app sets Gradle up"
        for step in steps:
            assert step.get("with", {}).get("cache-disabled") in (True, "true"), step
