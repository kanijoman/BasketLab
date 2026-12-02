"""What a pull request changes decides what the CI runs (#1152, #1151): ``python scripts/ci_scope.py --base origin/main`` (or ``--files a b``) prints ``docs_only=true|false`` and ``android=true|false`` for the step output of a workflow;
``--docs-tests`` prints the tests that read the documentation, the only ones a documentation-only pull request still has to pass.

Documentation is the ``docs/`` tree and the markdown files of the root (``CLAUDE.md``, ``README.md``). Anything else, or nothing known (a push to ``main``, a manual run), runs everything.
The native part of the app is its Android project, the configuration of Capacitor, its dependencies, the action that builds it and its workflow: only then does a pull request need the Gradle build (the
web part of the app, ``live_core`` and the vectors are tested by the web job).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List

ROOT = Path(__file__).resolve().parents[1]
_DOCS = re.compile(r"^(docs/.+|[^/]+\.md)$")
_READS_DOCS = re.compile(r"docs/|\.md\b")
_NATIVE = re.compile(r"^(apps/live-android/(android/|capacitor\.config\.|package(-lock)?\.json$)|\.github/actions/android-build/|\.github/workflows/live-android\.yml$)")


def android_changed(files: Iterable[str]) -> bool:
    """True when a changed file is part of the native build of the app."""
    return any(_NATIVE.match(f.strip()) for f in files)


def docs_only(files: Iterable[str]) -> bool:
    """True when there are changed files and every one is documentation."""
    files = [f.strip() for f in files if f.strip()]
    return bool(files) and all(_DOCS.match(f) for f in files)


def docs_tests(root: Path = ROOT) -> List[str]:
    """The tests of the suite that read documentation (a path or a markdown file in their text), sorted: what a documentation-only pull request runs in place of the whole suite."""
    return sorted(f"tests/{p.name}" for p in (root / "tests").glob("test_*.py") if _READS_DOCS.search(p.read_text(encoding="utf-8", errors="replace")))


def changed_files(base: str) -> List[str]:
    return subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], capture_output=True, text=True, check=True, cwd=ROOT).stdout.split()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="What the CI runs for a pull request")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--base", help="the base ref of the pull request (the files are those of git diff base...HEAD)")
    group.add_argument("--files", nargs="*", help="the changed files, instead of asking git")
    group.add_argument("--docs-tests", action="store_true", help="print the tests that read documentation")
    args = parser.parse_args(argv)
    if args.docs_tests:
        print(" ".join(docs_tests()))
    else:
        files = args.files if args.files is not None else changed_files(args.base)
        print(f"docs_only={'true' if docs_only(files) else 'false'}")
        print(f"android={'true' if android_changed(files) else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
