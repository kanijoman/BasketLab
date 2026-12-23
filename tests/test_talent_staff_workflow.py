"""``talent-staff-data.yml`` exports who has access to Talent (#1375): ``decisions/clubs.json``, the ids of the clubs, which ``run_talent_data.py`` seals the publication for.

A club reads when the publication has its grant. The daily run of ``Talent data`` could be a day away, so when the list changes this workflow starts it: creating a club and launching this action is all
it takes. The step that saves the files runs here for real, against a local repository (the harness of ``test_archive_ext_push_race``)."""
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from test_archive_ext_push_race import BASH, git, repo, script_of  # noqa: F401  (the fixture of the repository)

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "talent-staff-data.yml").read_text(encoding="utf-8"))
STEPS = {s["name"]: s for s in WORKFLOW["jobs"]["export"]["steps"] if "name" in s}
ORDER = list(STEPS)
START = "Publish Talent for the clubs that changed"


def test_it_exports_the_clubs_next_to_the_decisions_before_saving_them():
    assert "npm run --silent ops:staff -- clubs ../archive-ext/decisions/clubs.json" in STEPS["Export the decisions and the copy"]["run"]
    assert ORDER.index("Export the decisions and the copy") < ORDER.index("Save the staff data") < ORDER.index(START)


def test_it_starts_the_publication_of_talent_only_when_the_clubs_changed_and_with_the_only_permission_it_needs():
    step = STEPS[START]
    assert "gh workflow run talent-data.yml" in step["run"] and step["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert step["if"] == "steps.config.outputs.ready == 'true' && steps.save.outputs.clubs == 'true'" and STEPS["Save the staff data"]["id"] == "save"
    assert WORKFLOW["permissions"] == {"contents": "read", "actions": "write"}
    assert "workflow_dispatch" in (yaml.safe_load((ROOT / ".github" / "workflows" / "talent-data.yml").read_text(encoding="utf-8")).get(True) or {})


@pytest.mark.skipif(BASH is None, reason="the scripts of the steps are bash")
@pytest.mark.parametrize("files, told", [
    ({"clubs.json": '{"format": 1, "clubs": ["a"]}', "links.json": "{}"}, "clubs=true\n"),
    ({"links.json": '{"format": 1, "decisions": [1]}'}, ""),
    ({}, ""),
], ids=["the clubs changed", "only a decision changed", "nothing changed"])
def test_saving_the_files_says_whether_the_clubs_changed(repo, files, told):  # noqa: F811
    job, output = repo["job"], repo["tmp"] / "output"
    (job / "decisions").mkdir()
    for name in ("clubs.json", "links.json"):
        (job / "decisions" / name).write_text("{}", encoding="utf-8")
    git("add", "decisions", cwd=job)
    git("commit", "-q", "-m", "decisions", cwd=job)
    git("push", "-q", "origin", "HEAD:main", cwd=job)
    for name, text in files.items():
        (job / "decisions" / name).write_text(text, encoding="utf-8")
    output.write_text("", encoding="utf-8")
    done = subprocess.run([shutil.which("bash"), "-e", "-c", script_of("talent-staff-data", None, "Save the staff data", "decisions")], cwd=repo["work"], capture_output=True, text=True,
                          env={"PATH": __import__("os").environ["PATH"], "HOME": str(repo["work"]), "PUSH_RETRY_PAUSE": "0", "GIT_TERMINAL_PROMPT": "0", "GITHUB_OUTPUT": str(output)})
    assert done.returncode == 0, done.stderr
    assert output.read_text(encoding="utf-8") == told
