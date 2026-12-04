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
