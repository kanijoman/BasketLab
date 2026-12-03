"""Every file a section of ``web-data`` runs is in the version of its code, and nothing the section never runs is (#1138).

The handler of the database (``src.database``) was a dependency of every section as a whole: its ``__init__`` imports the repository, the repository imports every mixin and the aggregation package
imports every pipeline, so touching any pipeline recomputed the 4,290 tasks of a publication. The packages that only re-export (``build_cache.FACADES``) count as text but are not followed: each section
declares the parts of the database it really uses (``web_data.SECTION_MODULES``). This test is what keeps the declarations honest: it runs each section on real games of FEB and FBCYL, records every
file of ``src`` that executes, and fails naming the file a section runs without depending on it.
"""
import inspect
import sys
import threading
from pathlib import Path

import mongomock
import pymongo
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import fbcyl_games  # noqa: E402
import games  # noqa: E402

from src.local_data.build_cache import module_files  # noqa: E402
from src.local_data.report_index import REPORT_MODULES  # noqa: E402
from src.local_data.sections import section_payload  # noqa: E402
from src.local_data.web_data import SECTION_MODULES  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
FEB, FBCYL = "L_F_-2_2025_2026_Liga_Regular_B", "FBCYL_1ª_FASE-GRUPO_A-1_2026_"
# What a version does not see on purpose: the rules of ``section_payload`` (when a section has nothing to publish; changing them needs ``build_cache.EPOCH`` raised, see its docstring)
NOT_SEEN = {"src/local_data/sections.py"}


@pytest.fixture()
def handler(monkeypatch):
    from src.database import shared_handler as _shared

    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    _shared.shared_handler.cache_clear()
    handler = _shared.shared_handler()
    db = handler.connection.client["BASKETBALL"]
    db[FEB].insert_many(games.build_games())
    db[FBCYL].insert_many(fbcyl_games.build_games())
    yield handler
    _shared.shared_handler.cache_clear()


def _ran(work) -> set:
    """The files of ``src`` whose functions run during ``work()`` (every thread). Importing a module (its body and the bodies of its classes) is not running it: the ``__init__`` of
    ``src.services`` imports every service, and what a module defines at import shapes nothing until one of its functions runs."""
    seen = set()

    def profile(frame, event, _arg):
        if event == "call" and frame.f_code.co_flags & inspect.CO_OPTIMIZED and frame.f_code.co_filename.startswith(SRC):      # a function: not a module nor a class body
            seen.add(Path(frame.f_code.co_filename).relative_to(REPO).as_posix())

    sys.setprofile(profile)
    threading.setprofile(profile)
    try:
        work()
    finally:
        sys.setprofile(None)
        threading.setprofile(None)
    return seen


def _closure(declared) -> set:
    return {p.relative_to(REPO).as_posix() for m in ([declared] if isinstance(declared, str) else declared) for p in module_files(m)}


@pytest.mark.parametrize("section", sorted(SECTION_MODULES))
def test_every_file_a_section_runs_is_in_its_version(handler, section):
    db = handler.connection.client["BASKETBALL"]
    ran = _ran(lambda: [section_payload(section, handler, db, name) for name in (FEB, FBCYL)])
    missing = sorted(ran - _closure(SECTION_MODULES[section]) - NOT_SEEN)
    assert not missing, f"{section} runs files its version does not see (declare them in web_data.SECTION_MODULES): {missing}"


def test_every_file_the_team_reports_run_is_in_their_version(handler):
    from src.local_data.team_reports import build_reports

    ran = _ran(lambda: [list(build_reports(handler, name)) for name in (FEB, FBCYL)])
    missing = sorted(ran - _closure(REPORT_MODULES["reports"]))
    assert not missing, f"the team reports run files their version does not see (declare them in report_index.REPORT_MODULES): {missing}"


PIPELINE = "src/database/aggregation/fbcyl_pipeline.py"          # the season pipeline of FBCYL: possessions read it, most sections never run it


def test_a_pipeline_a_section_never_runs_is_not_part_of_its_version():
    """The regression of #1138: ``HANDLER = "src.database"`` made this file (and every other one of ``src/database``) part of every section."""
    never = [s for s in SECTION_MODULES if s not in ("possessions", "possession_csv", "inout")]          # IN/OUT imports it: its player rows of FBCYL (``fbcyl_player_rows``) use it
    assert [s for s in never if PIPELINE in _closure(SECTION_MODULES[s])] == []
    assert PIPELINE in _closure(SECTION_MODULES["possessions"])



def test_the_scouting_that_cannot_be_traced_depends_on_the_whole_database():
    """The scouting replays the games with ``$dateFromString``, which mongomock does not implement, so it cannot be traced here: it keeps every file of ``src/database`` in its version
    (it can only be computed more often, never kept stale)."""
    database = {p.relative_to(REPO).as_posix() for p in (REPO / "src" / "database").rglob("*.py") if "__pycache__" not in p.parts}
    assert database <= _closure(REPORT_MODULES["scouting"])


# ---- #1256: what only WRITES the publication shapes no figure --------------------------------------------------------------------------------------------------------------------------
WRITES_THE_PUBLICATION = ("contract.py", "split_manifest.py", "web_data.py", "report_index.py", "archive_freshness.py", "parallel_sections.py")


@pytest.mark.parametrize("name", sorted({**SECTION_MODULES, **REPORT_MODULES}))
def test_no_section_depends_on_the_modules_that_only_write_the_publication_1256(name):
    """The contract, the split of the manifest, the build of the competitions and the freshness of the archive decide how files are written, not what IN/OUT, the reports or any section calculate: with them in
    the closure of ``inout`` a change of the contract recomputed it in the 429 competitions (1,055 s of 1,250) without a datum changing. ``publication.py`` (three helpers that the exporters import, unchanged
    since #1165) and ``build_stats.py`` (the live packages' entry point imports it) are small and stable: they stay."""
    declared = {**SECTION_MODULES, **REPORT_MODULES}[name]
    files = {p.relative_to(REPO).as_posix() for p in module_files(declared) } if isinstance(declared, str) else _closure(declared)
    assert not [f for f in files if f.startswith("src/local_data/") and f.rsplit("/", 1)[-1] in WRITES_THE_PUBLICATION], f"{name} depends on a module that only writes the publication"
