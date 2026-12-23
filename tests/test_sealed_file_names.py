"""A name of a sealed file is always the same bytes (#1393).

The browser keeps every sealed file by its URL (#1142) and the key of each one travels in the manifest, not in the file. ``seal_file`` named a file after the hash of its PLAIN content, but sealing is
random: the same content sealed twice was the same name with other bytes, and the copy the browser kept did not open with the new manifest («… publicado está dañado») until that content changed.
"""
import json
from pathlib import Path

import pytest

from src.live_prep.package_crypto import DecryptionError
from src.live_prep.package_scopes import open_sealed, scope_key
from src.live_prep.package_sealing import ScopedSealer
from src.local_data.export import file_name
from src.local_data.team_reports import _dump, report_scopes, seal_file

MASTER = "a-master-secret-for-the-tests"
FEB = "L_F_-2_2025_2026_Liga_Regular_B"
STEM = f"{FEB}|rival|101"
# two scouting reports as the publication writes them (the ones of ``TeamReportService`` over the games of the fixtures, ``report_vectors.py``)
PLAIN, OTHER = [_dump(case["report"]) for case in json.loads((Path(__file__).resolve().parent / "local_vectors" / "report_html.json").read_text(encoding="utf-8"))["cases"] if case["report"]["mode"] == "rival"][:2]
TEAMS = ["101", "102", "103"]


class Browser:
    """What a browser keeps between visits: the first bytes it got from each URL, for ever."""

    def __init__(self):
        self.kept = {}

    def open(self, out, entry):
        raw = self.kept.setdefault(entry["file"], (out / entry["file"]).read_bytes())
        return open_sealed(json.loads(raw), entry["wraps"], {"abierto": scope_key(MASTER, "abierto")})


def _seal(out, plain=PLAIN, teams=TEAMS, kept=None, open_access=True):
    return seal_file(out, STEM, plain, report_scopes("rival", "101", teams, FEB), ScopedSealer(MASTER, open_access=open_access), kept, "reports/")


@pytest.mark.parametrize("again", [
    pytest.param(lambda out, first: _seal(out, teams=TEAMS + ["104"], kept=first), id="a team joins the competition: one more club reads the report"),
    pytest.param(lambda out, first: _seal(out, teams=TEAMS[:2], kept=first), id="a club no longer reads it"),
    pytest.param(lambda out, first: _seal(out, kept=None), id="the previous publication could not be downloaded"),
    pytest.param(lambda out, first: _seal(out, kept=_seal(out, plain=OTHER, kept=first)), id="the content goes back to what it was"),
])
def test_the_copy_a_browser_kept_still_opens_when_the_same_content_is_sealed_again_regression_1393(tmp_path, again):
    browser = Browser()
    first = _seal(tmp_path)
    assert browser.open(tmp_path, first) == PLAIN
    second = again(tmp_path, first)
    assert second["wraps"] != first["wraps"] and browser.open(tmp_path, second) == PLAIN, "it is another file: it cannot have the name of the first one"


def test_a_file_that_is_sealed_again_does_open_with_its_old_name_only_with_its_old_key(tmp_path):
    """Why the name has to change: the bytes of the first seal and the key of the second one do not go together."""
    first = _seal(tmp_path)
    old = json.loads((tmp_path / first["file"]).read_bytes())
    second = _seal(tmp_path, teams=TEAMS + ["104"], kept=first)
    keys = {"abierto": scope_key(MASTER, "abierto")}
    assert open_sealed(old, first["wraps"], keys) == PLAIN
    with pytest.raises(DecryptionError):
        open_sealed(old, second["wraps"], keys)


def test_what_did_not_change_keeps_its_file_its_bytes_and_its_key(tmp_path):
    first = _seal(tmp_path)
    before = (tmp_path / first["file"]).read_bytes()
    assert _seal(tmp_path, kept=first) == first and (tmp_path / first["file"]).read_bytes() == before
    assert first["file"].startswith("reports/") and first["file"].isascii() and first["sha256"][:12] in first["file"]


def test_a_file_published_before_1393_keeps_its_name_too_nothing_has_to_be_published_again(tmp_path):
    """The files that are out there are called ``<stem>|<hash of the content>``: as long as they say the same, they stay as they are."""
    first = _seal(tmp_path)
    named = "reports/" + file_name(f"{STEM}|{first['sha256'][:12]}")
    (tmp_path / first["file"]).rename(tmp_path / named)
    old = {**first, "file": named}
    assert _seal(tmp_path, kept=old) == old and [p.name for p in (tmp_path / "reports").iterdir()] == [named.split("/")[1]]


def test_a_file_of_another_place_is_not_taken_for_this_one_even_with_the_same_content(tmp_path):
    other = seal_file(tmp_path, f"{FEB}|own|101", PLAIN, report_scopes("rival", "101", TEAMS, FEB), ScopedSealer(MASTER), None, "reports/")
    assert _seal(tmp_path, kept=other)["file"] != other["file"]
