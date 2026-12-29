"""Every npm dependency the web and the live app declare is used (#1422). ``axios``, ``d3`` and ``react-hot-toast`` stayed in the web, and ``@capacitor/browser`` in the app, long after the last file that imported them:
nobody notices, and each one still brings its updates, its reviews and its security warnings (a Capacitor plugin also travels inside the app)."""
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKSPACES = ("frontend", "apps/live-android")
SOURCES = re.compile(r"\.(ts|tsx|js|mjs|cjs|css|html)$")
IMPORT = re.compile(r"""(?:\bfrom|\bimport|\brequire\(|\bimport\(|\bmock\()\s*['"]([^'"./\s][^'"\s]*)['"]""")
# who is used without a file that imports it, and by whom
NOT_IMPORTED = {
    "@capacitor/android": "the native project of the app",
    "@testing-library/dom": "@testing-library/react asks for it",
    "autoprefixer": "postcss.config.js",
    "eslint": "the script lint",
    "jsdom": "the environment of vitest",
    "postcss": "Vite, to run Tailwind",
    "tsx": "the script ops:staff",
    "typescript": "tsc, in the scripts",
    "vite": "the scripts dev and build",
}


def _package(imported):
    return "/".join(imported.split("/")[:2 if imported.startswith("@") else 1])


def _imported(text):
    return {_package(name) for name in IMPORT.findall(text)}


def _declared(workspace):
    package = json.loads((ROOT / workspace / "package.json").read_text(encoding="utf-8"))
    return {*package["dependencies"], *package["devDependencies"]}


def _used(workspace):
    files = subprocess.run(["git", "ls-files", workspace], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    return set().union(*(_imported((ROOT / name).read_text(encoding="utf-8")) for name in files if SOURCES.search(name)))


def _unused(declared, used):
    """What nobody imports and is not in the list. The types of a package go with it, and the ones of Node with nobody."""
    return sorted(name for name in declared - used - set(NOT_IMPORTED) if not (name.startswith("@types/") and name[7:] in {"node", *declared}))


@pytest.mark.parametrize("workspace", WORKSPACES)
def test_every_dependency_is_used(workspace):
    assert _unused(_declared(workspace), _used(workspace)) == [], "nobody imports them: `npm uninstall`, or say who uses them in NOT_IMPORTED"


def test_the_list_of_exceptions_has_nobody_left_over():
    assert set(NOT_IMPORTED) <= set().union(*map(_declared, WORKSPACES))


@pytest.mark.parametrize("line, package", [
    ("import { a } from 'lib'", "lib"),
    ("import type { A } from '@scope/lib/deep'", "@scope/lib"),
    ("import '@scope/lib'", "@scope/lib"),
    ("const { a } = await import(\"lib/sub\")", "lib"),
    ("vi.mock('lib', () => ({}))", "lib"),
    ("@import '@scope/lib/index.css';", "@scope/lib"),
])
def test_the_ways_a_file_uses_a_package(line, package):
    assert _imported(line) == {package}


def test_a_file_of_the_project_or_a_word_in_a_text_is_not_a_package():
    assert _imported("import { a } from './lib'\nimport b from '../lib'\n// taken from 'some place'\nconst from = 'x'") == set()


def test_the_types_of_a_package_are_left_over_when_it_is():
    assert _unused({"d3", "@types/d3", "@types/node", "react", "@types/react"}, {"react"}) == ["d3"]
    assert _unused({"@types/d3", "react"}, {"react"}) == ["@types/d3"]


@pytest.mark.parametrize("workspace", WORKSPACES)
def test_the_tests_run_on_the_vite_that_builds_what_is_published(workspace):
    """vitest 4 does not take Vite 5 and brought its own copy of the 8 (#1421): the tests ran on one and the web was built with another."""
    packages = json.loads((ROOT / workspace / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    assert [path for path in packages if path.endswith("node_modules/vite")] == ["node_modules/vite"]
