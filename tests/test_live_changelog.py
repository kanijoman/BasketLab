"""Notes of the Live release by feature, from the app's CHANGELOG (issue #1381).

The notes of the 0.13.0 release listed the 17 pull requests merged that week (most of them Talent, data and CI) and Play got
«Feedback 0.12.0: … (Closes #1346, #1347, #1348)». Now each pull request that changes what the staff notices writes one line in
``apps/live-android/CHANGELOG.md`` and the release takes the new lines since the previous tag. The history is a real git repository
(a temporary one), with real tags: the step that failed on the runner failed on a tag that was not in the checkout.
"""
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import live_changelog as changelog  # noqa: E402

spec = importlib.util.spec_from_file_location("live_android_release", ROOT / "scripts" / "live_android_release.py")
release = importlib.util.module_from_spec(spec)
sys.modules["live_android_release"] = release
spec.loader.exec_module(release)

GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
PATH = "apps/live-android/CHANGELOG.md"
HEAD = "# Novedades de BasketLab Live\n\nUna línea por cambio que el staff nota.\n\n"


class Repo:
    """A git repository in a temporary folder: commits that write the CHANGELOG (or any file), tags, and the ``run_git`` of the script over it."""

    def __init__(self, path: Path):
        self.path = path
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.path, check=True, capture_output=True, text=True, encoding="utf-8", env=GIT_ENV).stdout

    def write(self, name: str, text: str, message: str) -> None:
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-q", "-m", message)

    def changelog(self, body: str, message: str = "changelog") -> None:
        self.write(PATH, HEAD + body, message)

    def tag(self, name: str) -> None:
        self.git("tag", name)


@pytest.fixture()
def repo(tmp_path):
    return Repo(tmp_path)


RELEASED = "## 0.13.0\n\n- [Novedad] Faltas de equipo del cuarto en la tarjeta del marcador.\n\n"


# --- which lines are new --------------------------------------------------------------------

def test_the_lines_written_since_the_previous_release_are_the_notes_and_the_ones_already_released_are_not(repo):
    repo.changelog(RELEASED + "## Sin publicar\n\n- [Mejora] Ya estaba al publicar la 0.13.0.\n")
    repo.tag("live-android-v0.13.0")
    repo.changelog(RELEASED + "## Sin publicar\n\n- [Mejora] Ya estaba al publicar la 0.13.0.\n- [Corrección] «Buscar actualización» ya no se queda colgado.\n")
    assert changelog.changelog_entries(repo.git, "live-android-v0.13.0") == [("Corrección", "«Buscar actualización» ya no se queda colgado.")]


def test_renaming_sin_publicar_to_the_version_after_the_release_does_not_bring_its_lines_back(repo):
    repo.changelog("## Sin publicar\n\n- [Novedad] Aviso de versión nueva.\n")
    repo.tag("live-android-v0.13.0")
    repo.changelog("## 0.13.0\n\n- [Novedad] Aviso de versión nueva.\n\n## Sin publicar\n\n- [Mejora] Algo nuevo.\n")
    assert changelog.changelog_entries(repo.git, "live-android-v0.13.0") == [("Mejora", "Algo nuevo.")]


def test_a_version_section_newer_than_the_previous_tag_counts_and_an_older_one_does_not(repo):
    repo.changelog("## 0.12.0\n\n- [Mejora] Vieja.\n")
    repo.tag("live-android-v0.13.0")
    repo.changelog("## 0.12.0\n\n- [Mejora] Vieja.\n- [Mejora] Añadida tarde a una versión vieja.\n\n## 0.14.0\n\n- [Novedad] De la 0.14.0.\n")
    assert changelog.changelog_entries(repo.git, "live-android-v0.13.0") == [("Novedad", "De la 0.14.0.")]


def test_the_first_release_with_a_changelog_takes_every_line(repo):
    repo.write("apps/live-android/src/app.ts", "x", "app")
    repo.tag("live-android-v0.13.0")                                   # the CHANGELOG did not exist yet at the previous tag
    repo.changelog("## Sin publicar\n\n- [Corrección] Una.\n- [Mejora] Otra.\n")
    assert changelog.changelog_entries(repo.git, "live-android-v0.13.0") == [("Corrección", "Una."), ("Mejora", "Otra.")]
    assert changelog.changelog_entries(repo.git, None) == [("Corrección", "Una."), ("Mejora", "Otra.")]


def test_a_previous_tag_missing_from_the_checkout_is_an_error_not_an_empty_history_regression(repo):
    """0.13.0 (18/12/2026): ``git log`` failed on a tag that was not in the checkout and the step still came out green with a generic note."""
    repo.changelog("## Sin publicar\n\n- [Mejora] Una.\n")
    with pytest.raises(subprocess.CalledProcessError):
        changelog.changelog_entries(repo.git, "live-android-v0.12.0")
    with pytest.raises(subprocess.CalledProcessError):
        changelog.changelog_entries(repo.git, None, "live-android-v0.13.0")


# --- how they read ----------------------------------------------------------------------------

def test_the_notes_are_grouped_new_things_first_and_a_group_without_lines_is_not_written():
    notes = changelog.render_release_notes([("Corrección", "C1."), ("Novedad", "N1."), ("Corrección", "C2.")])
    assert notes == "## Novedades\n- N1.\n\n## Correcciones\n- C1.\n- C2.\n"


def test_the_notes_fit_in_the_limit_of_play_with_whole_bullets_in_order_of_importance_and_the_rest_counted():
    entries = [("Corrección", f"Corrección número {i} con un texto de longitud media para llenar.") for i in range(10)] + [("Novedad", "La novedad va primero.")]
    notes = changelog.render_release_notes(entries)
    assert len(notes) <= 500
    assert notes.startswith("## Novedades\n- La novedad va primero.\n")
    kept = [line for line in notes.splitlines() if line.startswith("- ")]
    assert all(line[2:] in {t for _, t in entries} for line in kept)                     # no bullet cut in the middle
    assert notes.rstrip().endswith(f"… y {len(entries) - len(kept)} cambios más")


def test_the_body_of_the_release_says_the_notes_for_the_staff_first_and_folds_the_pull_requests():
    body = changelog.release_body("## Correcciones\n- Una.\n", "* fix(talent): algo by @x in https://github.com/r/pull/1")
    assert body.startswith("## Correcciones\n- Una.\n")
    assert "<details><summary>Cambios técnicos</summary>" in body and "fix(talent)" in body.split("<details>")[1]


def test_the_app_notes_are_the_changelog_lines_in_order_of_importance_without_issue_numbers(repo, capsys):
    repo.changelog("## Sin publicar\n\n- [Corrección] Arreglo.\n- [Novedad] Novedad.\n- [Mejora] Mejora.\n")
    assert release.main(["app-notes", "--since", ""], run_git=repo.git) == 0
    assert capsys.readouterr().out == "* Novedad.\n* Mejora.\n* Arreglo.\n"


def test_the_play_notes_are_the_same_lines_and_keep_a_word_before_a_colon():
    """The prefix of a commit (``fix(live):``) goes, a line of the CHANGELOG that starts «Marcador: …» keeps its word."""
    assert release.play_notes("* Marcador: las faltas se ven.\n* fix(live): un arreglo (#12)") == "• Marcador: las faltas se ven.\n• Un arreglo"


def test_without_changelog_lines_the_notes_are_still_the_pull_requests_that_touched_the_app(repo, capsys):
    repo.write("apps/live-android/src/app.ts", "x", "base")
    repo.tag("live-android-v0.13.0")
    repo.write("apps/live-android/package.json", "{}", "fix(live): dependencia de la app (#5)")
    assert release.main(["app-notes", "--since", "live-android-v0.13.0"], run_git=repo.git) == 0
    assert capsys.readouterr().out == "* fix(live): dependencia de la app (#5)\n"


def test_the_changelog_command_writes_the_body_of_the_release_with_the_technical_list_folded(repo, tmp_path, capsys):
    repo.changelog("## Sin publicar\n\n- [Mejora] Mejora.\n")
    generated = tmp_path / "generated.md"
    generated.write_text("* chore(deps): bump by @dependabot in https://github.com/r/pull/9\n", encoding="utf-8")
    assert release.main(["changelog", "--since", "", "--generated", str(generated)], run_git=repo.git) == 0
    out = capsys.readouterr().out
    assert out.startswith("## Mejoras\n- Mejora.\n")
    assert "chore(deps)" in out.split("<details>", 1)[1]


def test_the_changelog_command_without_lines_keeps_the_generated_notes(repo, tmp_path, capsys):
    repo.write("apps/live-android/src/app.ts", "x", "base")
    generated = tmp_path / "generated.md"
    generated.write_text("* chore(deps): bump\n", encoding="utf-8")
    assert release.main(["changelog", "--since", "", "--generated", str(generated)], run_git=repo.git) == 0
    assert capsys.readouterr().out == "* chore(deps): bump\n"


@pytest.mark.parametrize("command", ["app-notes", "changelog"])
def test_a_history_it_cannot_read_stops_with_a_clear_error_instead_of_a_generic_note_regression(repo, capsys, command):
    repo.changelog("## Sin publicar\n\n- [Mejora] Una.\n")
    assert release.main([command, "--since", "live-android-v0.12.0", "--until", "HEAD"], run_git=repo.git) != 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "live-android-v0.12.0" in captured.err and "historial" in captured.err


# --- the CHANGELOG of the repository ----------------------------------------------------------

def test_every_line_of_the_real_changelog_is_a_known_kind_and_short_enough_for_the_play_notes():
    text = (ROOT / PATH).read_text(encoding="utf-8")
    bullets = [line for line in text.splitlines() if line.startswith("- ")]
    assert bullets, "the CHANGELOG has no lines"
    for line in bullets:
        assert re.match(r"^- \[(Novedad|Mejora|Corrección)\] \S", line), line
        assert not re.search(r"#\d+", line), f"no issue numbers for the staff: {line}"
    assert changelog.long_entries(text) == []


def test_long_entries_finds_the_lines_over_90_characters():
    assert changelog.long_entries(f"- [Mejora] {'x' * 91}\n- [Mejora] {'y' * 90}\n") == ["x" * 91]


# --- the workflows ----------------------------------------------------------------------------

def test_the_summary_for_play_reads_the_history_up_to_the_built_commit_and_fails_if_it_cannot_regression():
    """The tag of the version is created by the release after the checkout: ``--until "$TAG"`` was not in the clone, and without
    pipefail the failure of the first command of the pipe was hidden by ``tee``."""
    workflow = (ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8")
    step = workflow.split("name: Summary for the manual upload to Play Console", 1)[1].split("\n      - ", 1)[0]
    assert "set -o pipefail" in step
    assert '--until "$TAG"' not in step and '--until "$GITHUB_SHA"' in step


def test_the_weekly_release_publishes_the_body_written_from_the_changelog():
    workflow = (ROOT / ".github" / "workflows" / "live-android-release.yml").read_text(encoding="utf-8")
    assert "live_android_release.py changelog" in workflow
    assert 'release_body=$(cat release-body.md)' in workflow


# --- review of #1388 --------------------------------------------------------------------------

def test_a_missing_previous_tag_is_an_error_even_when_the_built_commit_has_no_changelog(repo):
    repo.write("apps/live-android/src/app.ts", "x", "app")
    with pytest.raises(subprocess.CalledProcessError):
        changelog.changelog_entries(repo.git, "live-android-v0.12.0")


def test_the_count_of_the_rest_fits_in_the_limit_even_with_four_digits():
    entries = [("Novedad", "x" * n) for n in (75, 75, 75, 75, 75, 73)] + [("Novedad", "y" * 75)] * 1000
    notes = changelog.render_release_notes(entries)
    assert len(notes) <= 500 and notes.rstrip().endswith("cambios más")


def test_no_line_of_the_real_changelog_ends_in_an_ellipsis_the_play_notes_would_take_it_for_a_cut_title():
    text = (ROOT / PATH).read_text(encoding="utf-8")
    assert [line for line in text.splitlines() if line.startswith("- ") and line.rstrip().endswith("…")] == []


def test_the_summary_for_play_is_written_only_after_the_notes_were_read():
    workflow = (ROOT / ".github" / "workflows" / "live-android.yml").read_text(encoding="utf-8")
    step = workflow.split("name: Summary for the manual upload to Play Console", 1)[1].split("\n      - ", 1)[0]
    assert re.search(r'notes=\$\(python3 scripts/live_android_release\.py app-notes [^\n]*\)\n', step), step
    assert "app-notes" not in step.split("notes=$(", 1)[1].split("\n", 1)[1]           # read once, before play-summary and tee
