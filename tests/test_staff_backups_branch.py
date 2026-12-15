"""The cold backups of the staff database live on their OWN branch of ``basketlab-archive-ext`` and that branch is REWRITTEN every day (#1367, review of #1371): a copy the retention removes must not stay
reachable in the history of the repository, or the 12 months promised after a deletion by the RGPD would be a lie. These tests run the real script against a local remote."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "publish_staff_backups.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="the script is bash")
ENV = {"PATH": os.environ["PATH"], "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_TERMINAL_PROMPT": "0"}


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env={**ENV, "HOME": str(cwd)}).stdout


def publish(folder: Path, remote: Path):
    return subprocess.run([BASH, "-e", str(SCRIPT), str(folder), str(remote), "staff-backups"], capture_output=True, text=True, env={**ENV, "HOME": str(folder.parent)})


@pytest.fixture
def remote(tmp_path):
    bare = tmp_path / "remote.git"
    git("init", "-q", "--bare", "-b", "main", str(bare), cwd=tmp_path)
    return bare


def files_on_branch(tmp_path, remote):
    check = tmp_path / "check"
    shutil.rmtree(check, ignore_errors=True)
    git("clone", "-q", "--branch", "staff-backups", str(remote), str(check), cwd=tmp_path)
    return sorted(p.name for p in (check / "backups").iterdir()), check


def test_the_branch_has_one_commit_with_only_the_copies_that_are_kept_and_the_removed_one_is_gone_for_good(tmp_path, remote):
    work = tmp_path / "work"
    (work / "backups").mkdir(parents=True)
    (work / "backups" / "talent-2026-01-01.bin").write_bytes(b"old-person-data")
    (work / "backups" / "talent-2026-12-01.bin").write_bytes(b"keep")
    assert publish(work, remote).returncode == 0
    old_blob = git("hash-object", "backups/talent-2026-01-01.bin", cwd=work).strip()

    # the next day: the retention removed the old one, a new one arrives; the clone of the job is the branch as it was
    clone = tmp_path / "work2"
    git("clone", "-q", "--branch", "staff-backups", str(remote), str(clone), cwd=tmp_path)
    (clone / "backups" / "talent-2026-01-01.bin").unlink()
    (clone / "backups" / "talent-2026-12-02.bin").write_bytes(b"new")
    done = publish(clone, remote)
    assert done.returncode == 0, done.stderr

    names, check = files_on_branch(tmp_path, remote)
    assert names == ["talent-2026-12-01.bin", "talent-2026-12-02.bin"]
    assert git("rev-list", "--count", "HEAD", cwd=check).strip() == "1"                         # no history to dig the removed copy out of
    objects = git("rev-list", "--objects", "--all", cwd=check)
    assert old_blob not in objects


def test_the_first_publication_creates_the_branch_and_publishing_does_not_touch_main(tmp_path, remote):
    seed = tmp_path / "seed"
    git("clone", "-q", str(remote), str(seed), cwd=tmp_path)
    (seed / "README").write_text("archive", encoding="utf-8")
    git("add", "README", cwd=seed)
    git("commit", "-q", "-m", "seed", cwd=seed)
    git("push", "-q", "origin", "HEAD:main", cwd=seed)
    work = tmp_path / "work"
    (work / "backups").mkdir(parents=True)
    (work / "backups" / "talent-2026-12-01.bin").write_bytes(b"x")
    assert publish(work, remote).returncode == 0
    assert git("ls-tree", "-r", "--name-only", "main", cwd=remote).split() == ["README"]


def test_an_empty_folder_is_not_published_and_fails(tmp_path, remote):
    work = tmp_path / "work"
    work.mkdir()
    assert publish(work, remote).returncode != 0
