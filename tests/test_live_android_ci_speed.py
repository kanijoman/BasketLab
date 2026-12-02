"""The pull request of the app is fast (#1151): the APK and the Play bundle are built only for a release or when the native part can have changed (they waited for the web job for 300 s and 255 s on every
pull request and only a release uses them), the crests are cached between runs (a key per week) and the build asks nothing of FEB when they were restored."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8"))
ACTION = yaml.safe_load((ROOT / ".github" / "actions" / "android-build" / "action.yml").read_text(encoding="utf-8"))
JOBS = WORKFLOW["jobs"]
RELEASE = "startsWith(github.ref, 'refs/tags/live-android-v') || github.event_name == 'workflow_dispatch'"


def test_a_job_tells_whether_the_native_part_changed_in_the_pull_request():
    scope = JOBS["scope"]
    assert "android" in scope["outputs"]
    assert any(s.get("with", {}).get("fetch-depth") == 0 for s in scope["steps"])
    step = next(s for s in scope["steps"] if "ci_scope.py" in s.get("run", ""))
    assert "pull_request" in step["if"] and "--base origin/${{ github.base_ref }}" in step["run"] and "$GITHUB_OUTPUT" in step["run"] and step["id"] == "scope"


def test_the_apk_and_the_bundle_are_built_for_a_release_or_when_the_native_part_changed_and_not_on_every_pull_request():
    for name in ("apk", "aab"):
        job = JOBS[name]
        assert set(job["needs"]) == {"web", "scope"}
        assert RELEASE in job["if"] and "needs.scope.outputs.android == 'true'" in job["if"]


def test_the_release_still_builds_both_and_attaches_the_bundle():
    attach = JOBS["attach-aab"]
    assert RELEASE == attach["if"] and set(attach["needs"]) == {"apk", "aab"}


def _cache_step(steps):
    return next(s for s in steps if "actions/cache" in str(s.get("uses", "")) and s["with"]["path"].endswith("public/logos"))


def test_the_crests_are_cached_by_week_in_the_web_job_and_in_the_build_of_the_bundle():
    for steps in (JOBS["web"]["steps"], ACTION["runs"]["steps"]):
        cache = _cache_step(steps)
        assert "week" in cache["with"]["key"] and cache["id"]
        week = next(s for s in steps if "date -u +%G-%V" in s.get("run", ""))
        assert week["id"] and steps.index(week) < steps.index(cache)


def test_the_builds_say_that_the_crests_were_restored_so_that_fetch_logos_asks_nothing_of_feb():
    web = JOBS["web"]["steps"]
    build = next(s for s in web if s.get("run", "").strip() == "npm run build")
    assert build["env"]["LOGOS_CACHED"] == "${{ steps.logos.outputs.cache-hit }}"
    sync = next(s for s in ACTION["runs"]["steps"] if "cap:sync" in s.get("run", ""))
    assert sync["env"]["LOGOS_CACHED"] == "${{ steps.logos.outputs.cache-hit }}"
