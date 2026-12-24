"""``talent-staff-data.yml`` exports what the staff writes and the publication of Talent uses: who has access (#1375, ``decisions/clubs.json``: the ids of the clubs the publication is sealed for) and the
decisions on the identity links (#1369, ``decisions/links.json``).

A club reads when the publication has its grant, and a decision reaches the profiles when it is published. The next run of ``Talent data`` could be a day away, so when either changes this workflow starts it
(#1400): creating a club and launching this action is all it takes. The step that saves the files runs here for real, against a local repository (the harness of ``test_archive_ext_push_race``)."""
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from test_archive_ext_push_race import BASH, git, repo, script_of  # noqa: F401  (the fixture of the repository)

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "talent-staff-data.yml").read_text(encoding="utf-8"))
STEPS = {s["name"]: s for s in WORKFLOW["jobs"]["export"]["steps"] if "name" in s}
ORDER = list(STEPS)
START = "Publish Talent with what changed"


def test_it_exports_the_clubs_next_to_the_decisions_before_saving_them():
    assert "npm run --silent ops:staff -- clubs ../archive-ext/decisions/clubs.json" in STEPS["Export the decisions and the copy"]["run"]
    assert ORDER.index("Export the decisions and the copy") < ORDER.index("Save the staff data") < ORDER.index(START)


def starts(event="schedule", attempt=1, changed="", ready="true"):
    """What the condition of the step says in a run of this workflow (the expressions it uses mean the same in Python)."""
    steps = SimpleNamespace(config=SimpleNamespace(outputs=SimpleNamespace(ready=ready)), save=SimpleNamespace(outputs=SimpleNamespace(changed=changed)))
    return eval(STEPS[START]["if"].replace("&&", "and").replace("||", "or"), {}, {"steps": steps, "github": SimpleNamespace(event_name=event, run_attempt=attempt)})


def test_it_starts_the_publication_of_talent_with_the_only_permission_it_needs():
    step = STEPS[START]
    assert "gh workflow run talent-data.yml" in step["run"] and step["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert STEPS["Save the staff data"]["id"] == "save" and WORKFLOW["permissions"] == {"contents": "read", "actions": "write"}
    assert "workflow_dispatch" in (yaml.safe_load((ROOT / ".github" / "workflows" / "talent-data.yml").read_text(encoding="utf-8")).get(True) or {})


@pytest.mark.parametrize("run, started", [
    (dict(changed="true"), True),
    (dict(), False),
    (dict(attempt=2), True),
    (dict(event="workflow_dispatch"), True),
    (dict(event="workflow_dispatch", ready="false"), False),
], ids=["the daily one found something new", "the daily one found the same", "run again: the first time the files were saved and the launch failed", "by hand: somebody wants it published",
        "with no database there is nothing to publish"])
def test_the_publication_starts_when_the_staff_changed_something_and_whenever_somebody_runs_it_themselves(run, started):
    assert starts(**run) is started


@pytest.mark.skipif(BASH is None, reason="the scripts of the steps are bash")
@pytest.mark.parametrize("files, told", [
    ({"clubs.json": '{"format": 1, "clubs": ["a"]}', "links.json": "{}"}, "changed=true\n"),
    ({"links.json": '{"format": 1, "decisions": [1]}'}, "changed=true\n"),
    ({}, ""),
], ids=["the clubs changed", "a decision changed", "nothing changed"])
def test_saving_the_files_says_whether_there_is_something_to_publish(repo, files, told):  # noqa: F811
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
