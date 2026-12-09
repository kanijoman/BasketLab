"""The pull request of the app is fast (#1151): the Play bundle is built only for a release or when the native part can have changed (it waited for the web job for 255 s on every
pull request and only a release uses it), the crests are cached between runs (a key per week) and the build asks nothing of FEB when they were restored."""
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


def test_the_bundle_is_built_for_a_release_or_when_the_native_part_changed_and_not_on_every_pull_request():
    job = JOBS["aab"]
    assert set(job["needs"]) == {"web", "scope"}
    assert RELEASE in job["if"] and "needs.scope.outputs.android == 'true'" in job["if"]


def test_the_release_is_made_with_the_bundle_and_nothing_else():
    """#1283: Google Play is the only way the app is distributed, so the job that attaches the bundle also creates the release of the version (the APK job did)."""
    attach = JOBS["attach-aab"]
    assert RELEASE == attach["if"] and set(attach["needs"]) == {"aab"}
    create = next(s for s in attach["steps"] if "action-gh-release" in str(s.get("uses", "")))
    assert create["with"]["files"] == "bundle/*.aab" and create["with"]["prerelease"] is True
    assert "inputs.release_body" in create["with"]["body"] and "dispatch" in create["with"]["tag_name"]


def test_no_apk_is_built_nor_published_and_nothing_points_to_one_regression():
    """#1283 (decision of 04/12/2026): the APK, its fixed link ``live-android-latest`` and the ``latest.json`` of the update notice are gone, with no emergency channel either."""
    assert "apk" not in JOBS and "notes" not in WORKFLOW[True]["workflow_dispatch"]["inputs"]       # PyYAML reads the key ``on`` as True
    for path in (ROOT / ".github" / "workflows" / "live-android.yml", ROOT / ".github" / "workflows" / "live-android-release.yml", ROOT / ".github" / "actions" / "android-build" / "action.yml"):
        text = path.read_text(encoding="utf-8")
        for word in ("assembleRelease", "live-android-latest", "latest.json", "basketlab-live.apk", "dist-apk"):
            assert word not in text, f"{path.name} still mentions {word}"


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
