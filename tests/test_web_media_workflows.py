"""The store of images shared by Analytics and Talent in the workflows (#1273).

Each publication downloads the ``web-media`` branch before building (``clone-web-media``), keeps its images there (``--media web-media``) and pushes them (``push-web-media``) BEFORE its own
data: a published reference to an image that is not there yet would be a missing photo. The push never forces (three publications add to the branch: a forced one would drop what another added)
and, when another one pushed first, it starts again on top of it (the files never change, so there is nothing to merge but the index of the other one).
"""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WRITERS = {"web-data.yml": "run_web_data.py", "web-data-ext.yml": "run_web_data_ext.py", "talent-data.yml": "run_talent_data.py"}


def _steps(workflow):
    data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return [s for job in data["jobs"].values() for s in job.get("steps", [])]


def _index(steps, test):
    found = [i for i, s in enumerate(steps) if test(s)]
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize("workflow, script", sorted(WRITERS.items()))
def test_a_publication_keeps_its_images_in_the_store_and_pushes_them_before_its_data(workflow, script):
    steps = _steps(workflow)
    clone = _index(steps, lambda s: s.get("uses") == "./.github/actions/clone-web-media")
    build = _index(steps, lambda s: script in (s.get("run") or ""))
    push = _index(steps, lambda s: s.get("uses") == "./.github/actions/push-web-media")
    data = _index(steps, lambda s: "git push -f" in (s.get("run") or ""))
    assert clone < build < push < data
    assert "--media web-media" in steps[build]["run"]
    assert "steps.build.conclusion == 'success'" in steps[push]["if"]                  # a red build pushes nothing: its images would be of a publication that never went out


def test_the_push_of_the_store_never_forces_and_starts_again_on_top_of_another_one():
    text = (ROOT / ".github" / "actions" / "push-web-media" / "action.yml").read_text(encoding="utf-8")
    assert "HEAD:web-media" in text and "pull" in text and "--rebase" in text
    assert " -f " not in text and "--force" not in text


def test_the_store_that_does_not_exist_yet_starts_empty():
    text = (ROOT / ".github" / "actions" / "clone-web-media" / "action.yml").read_text(encoding="utf-8")
    assert "--branch web-media" in text and "git init" in text


class TestTheCleaning:
    """``web-media-gc.yml`` (#1275): weekly, never beside a publication, and the branch is replaced with ONE commit only with a lease (the deleted images stay in the history of git otherwise)."""

    @staticmethod
    def _text():
        return (ROOT / ".github" / "workflows" / "web-media-gc.yml").read_text(encoding="utf-8")

    def test_it_runs_every_week_and_by_hand_with_a_group_of_its_own_that_waits_instead_of_cancelling(self):
        data = yaml.safe_load(self._text())
        triggers = data.get(True) or data["on"]                      # PyYAML reads ``on`` as True
        assert len(triggers["schedule"]) == 1 and "workflow_dispatch" in triggers
        assert data["concurrency"] == {"group": "web-media-gc", "cancel-in-progress": False} and data["permissions"] == {"contents": "write"}

    def test_it_does_not_run_while_a_publication_is_running(self):
        script = (ROOT / "scripts" / "publications_busy.sh").read_text(encoding="utf-8")
        for workflow in ("web-data.yml", "web-data-ext.yml", "talent-data.yml"):            # the three that write to the store
            assert workflow in script
        assert "in_progress" in script and "queued" in script
        steps = _steps("web-media-gc.yml")
        guard = _index(steps, lambda s: "publications_busy" in (s.get("run") or "") and "attempt" in (s.get("run") or ""))
        clean = _index(steps, lambda s: "run_media_gc.py" in (s.get("run") or ""))
        assert guard < clean

    def test_it_replaces_the_branch_with_one_commit_only_under_a_lease_and_never_forces_plainly(self):
        text = self._text()
        assert "--orphan" in text and "--force-with-lease=web-media:" in text
        assert not [line for line in text.splitlines() if "git push" in line and ("-f " in line or "--force " in line)]       # plain force would drop what a publication pushed meanwhile
        assert "run_media_gc.py --media web-media" in text

    def test_the_wait_has_time_to_finish_and_does_not_sleep_after_the_last_check_review_of_1288(self):
        data = yaml.safe_load(self._text())
        wait = next(s for s in _steps("web-media-gc.yml") if "publications_busy" in (s.get("run") or ""))
        assert data["jobs"]["clean"]["timeout-minutes"] >= 45                             # 6 checks and 5 pauses of 5 minutes are 25 of waiting, with room for the rest
        assert '[ "$attempt" -lt 6 ] && sleep 300' in wait["run"] or 'if [ "$attempt" -lt 6 ]' in wait["run"]

    def test_the_publications_are_asked_again_in_the_same_step_just_before_the_push_review_of_1288(self):
        """A publication that clones the branch before the cleaning pushes and pushes after would bring back an index that names a deleted image: the check is repeated in the step of the push, seconds
        before it (a publication that starts later takes minutes to clone the branch, and finds it cleaned). A group of concurrency shared with the publications is not used: GitHub drops the pending runs
        of a group, which would lose a publication."""
        push = next(s for s in _steps("web-media-gc.yml") if "--force-with-lease" in (s.get("run") or ""))
        assert push["run"].index("publications_busy") < push["run"].index("git push")

    def test_the_count_of_the_size_does_not_stop_the_step_when_there_is_no_folder_yet_review_of_1288(self):
        clean = next(s for s in _steps("web-media-gc.yml") if "run_media_gc.py" in (s.get("run") or ""))
        assert "du -sm web-media/m 2>/dev/null | cut -f1 || true" in clean["run"]            # ``pipefail``: a missing ``m/`` is zero MB, not a red step before the cleaning

    def test_a_guard_of_the_script_stops_the_step_instead_of_being_hidden_by_the_pipe(self):
        clean = next(s for s in _steps("web-media-gc.yml") if "run_media_gc.py" in (s.get("run") or ""))
        assert clean["shell"] == "bash" and "| tee" in clean["run"]                 # ``shell: bash`` runs with ``-eo pipefail``: the default of GitHub (``bash -e``) would go on with nothing deleted
