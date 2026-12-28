"""Guards of ``talent-rosters.yml`` (#905): the daily roster sweep is the ONLY writer of ``rosters/`` (and of ``players/`` and ``ncaa-rosters/``) in ``basketlab-archive-ext`` and a reader of everything else.

The workflow only runs on GitHub (secrets, SSH, a service container): these tests fix what can go wrong silently when someone edits it. A second writer on the folder would race, a write to the
main archive would break the rule that ``archive-refresh.yml`` is its only writer, and a push to a branch of this repository would be a surprise."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TEXT = (ROOT / ".github" / "workflows" / "talent-rosters.yml").read_text(encoding="utf-8")
WORKFLOW = yaml.safe_load(TEXT)
NAMED = [step for step in WORKFLOW["jobs"]["sweep"]["steps"] if "name" in step]
STEPS = {step["name"]: step for step in NAMED}
ORDER = [step["name"] for step in NAMED]


def _triggers():
    return WORKFLOW.get("on") or WORKFLOW.get(True)                # YAML 1.1 reads the key `on` as True


def test_it_runs_every_day_and_by_hand_with_a_season_filter_and_the_two_budgets():
    triggers = _triggers()
    assert len(triggers["schedule"]) == 1 and triggers["schedule"][0]["cron"].split()[2:] == ["*", "*", "*"]
    assert set(triggers["workflow_dispatch"]["inputs"]) == {"seasons", "budget", "players"}
    assert "run_roster_sweep.py" in triggers["pull_request"]["paths"] and "push" not in triggers      # nothing runs on a merge: the sweep is a daily job, not a build of the code


def test_it_has_its_own_concurrency_group_and_never_cancels_a_run_half_way():
    assert WORKFLOW["concurrency"]["group"] == "talent-rosters" and WORKFLOW["concurrency"]["cancel-in-progress"] is False


def test_the_only_thing_it_pushes_is_rosters_to_the_archive_ext_and_the_token_of_the_repository_cannot_write():
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert TEXT.count("git push") == 1 and "git push -q origin HEAD" in STEPS["Save the rosters"]["run"]
    assert "for folder in rosters players ncaa-rosters" in STEPS["Save the rosters"]["run"] and 'git add "$folder"' in STEPS["Save the rosters"]["run"] and "git add -A" not in STEPS["Save the rosters"]["run"]
    assert "x-access-token" not in TEXT                                  # no push with the token of this repository: web-data and talent-data are not touched here


def test_it_reads_the_main_archive_and_never_writes_it():
    assert STEPS["Restore the archive"]["uses"] == "./.github/actions/restore-archive"
    assert not [n for n in ORDER if n.startswith(("Scrape", "Fill DERIVED", "Save the archive"))]
    assert "ARCHIVE_DEPLOY_KEY" not in STEPS["Save the rosters"].get("env", {}) and "ARCHIVE_DEPLOY_KEY" not in STEPS["Download the rosters"]["env"]


def test_the_order_is_restore_download_sweep_save():
    names = ["Restore the archive", "Download the rosters", "Sweep the rosters", "Save the rosters"]
    assert [ORDER.index(n) for n in names] == sorted(ORDER.index(n) for n in names)


def test_what_did_answer_is_saved_even_if_the_sweep_ended_red_and_nothing_changed_is_no_commit():
    save = STEPS["Save the rosters"]
    assert "!cancelled()" in save["if"] and "pull_request" in save["if"]
    assert "git diff --cached --quiet" in save["run"] and "exit 0" in save["run"]


def test_a_failed_restore_or_clone_stops_the_run_and_a_pull_request_touches_no_secret():
    for name in ("Restore the archive", "Download the rosters"):
        assert "continue-on-error" not in STEPS[name] and STEPS[name]["if"] == "github.event_name != 'pull_request'"
    assert STEPS["Validate the entry points (pull requests)"]["if"] == "github.event_name == 'pull_request'"


def test_the_entry_point_imports_and_has_a_default_budget():
    import importlib

    module = importlib.import_module("run_roster_sweep")
    assert callable(module.main) and module.DEFAULT_BUDGET > 0


def test_the_ncaa_rosters_are_swept_after_the_feb_ones_even_if_those_failed_and_saved_with_them_in_the_same_commit():
    """#1293: the same job and the same writer (``ncaa-rosters/`` is another folder of the same repository, so nothing races); a red FEB sweep must not stop the NCAA one."""
    sweep = STEPS["Sweep the NCAA rosters"]
    assert "run_ncaa_roster_sweep.py --out archive-ext/ncaa-rosters" in sweep["run"] and "!cancelled()" in sweep["if"] and "pull_request" in sweep["if"]
    assert ORDER.index("Sweep the rosters") < ORDER.index("Sweep the NCAA rosters") < ORDER.index("Save the rosters")
    save = STEPS["Save the rosters"]
    assert "[ -d" in save["run"] and "ncaa-rosters/*.json" in save["if"]      # only the folders that exist
    assert "run_ncaa_roster_sweep.py" in _triggers()["pull_request"]["paths"] and "src/external/ncaa_roster_sweep.py" in _triggers()["pull_request"]["paths"]


def test_the_pages_of_the_players_are_read_after_the_rosters_even_if_those_failed_and_saved_in_the_same_commit():
    """#1412: the rosters say who is on one, so they go first. With a budget of its own: by hand, the first load (about 4,000 pages) fits in one run."""
    sweep = STEPS["Sweep the pages of the players"]
    assert sweep["run"] == 'python run_player_sweep.py --ext archive-ext --budget "$BUDGET"' and "!cancelled()" in sweep["if"] and "pull_request" in sweep["if"]
    assert sweep["env"] == {"MONGODB_CONNECTION_STRING": "${{ env.EPHEMERAL_MONGO }}", "BUDGET": "${{ inputs.players || '1500' }}"}
    assert ORDER.index("Sweep the rosters") < ORDER.index("Sweep the pages of the players") < ORDER.index("Save the rosters") and "players/*.json" in STEPS["Save the rosters"]["if"]
    assert "run_player_sweep.py" in _triggers()["pull_request"]["paths"] and "src/market/player_*.py" in _triggers()["pull_request"]["paths"]
    assert "run_player_sweep" in STEPS["Validate the entry points (pull requests)"]["run"]


def test_the_budget_of_the_workflow_is_the_one_of_the_entry_point_and_the_first_load_fits_in_the_time_of_the_job():
    import run_player_sweep

    assert _triggers()["workflow_dispatch"]["inputs"]["players"]["default"] == str(run_player_sweep.DEFAULT_BUDGET)
    assert WORKFLOW["jobs"]["sweep"]["timeout-minutes"] >= 4000 * 1.6 / 60 + 60               # 1.6 s per page, and an hour for the rest
