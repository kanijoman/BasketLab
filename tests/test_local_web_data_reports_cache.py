"""The reports and the scouting are not computed again when nothing they read changed (#1134).

``reports`` was the only work of a competition outside the build cache: 1,971 s of a run of 2,100 (93 %), recomputed in the 429 competitions on every publication. The team reports now reuse
their sealed files with the same fingerprint as the sections (rows and derived figures of the competition) and their own version of the code; the scouting of the rival also reads the cups and
the leagues of the season (the cup games of each team and the category of every rival) and the catalogue, so its fingerprint has all of them.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import games  # noqa: E402

from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.local_data import build_cache, team_reports, web_data  # noqa: E402
from src.local_data.web_data import publish_web_data  # noqa: E402
from tests.test_local_web_data import FBCYL, FEB, MASTER, cheap_lineups, handler  # noqa: E402,F401  (fixtures)
from tests.test_scouting_export import docs, factory  # noqa: E402,F401  (fixtures)

CUP = "COPA_LF2_2025_2026_Copa_Unica"          # a cup of the season of FEB: the scouting of its teams reads it


@pytest.fixture()
def built(monkeypatch):
    """The competitions whose team reports are built, in order."""
    seen = []
    real = team_reports.build_reports

    def counting(handler, name):
        seen.append(name)
        return real(handler, name)

    monkeypatch.setattr(team_reports, "build_reports", counting)
    return seen


@pytest.fixture()
def scouted(docs):  # noqa: F811
    """A scouting service that says which teams it scouted (the fake of ``test_scouting_export``: what it says does not depend on the games)."""
    seen = []
    make = factory(docs)

    def counting(handler):
        service = make(handler)
        real = service.build_scopes
        service.build_scopes = lambda collection, team_id, progress=None: (seen.append(collection), real(collection, team_id))[1]
        return service

    return seen, counting


def _publish(handler, out, names=(FEB, FBCYL), sealer=None, **kw):
    return publish_web_data(handler, out, sealer or ScopedSealer(MASTER), list(names), **kw)


def _files(out: Path) -> dict:
    return {str(p.relative_to(out)).replace("\\", "/"): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def test_a_publication_without_news_builds_no_report_and_changes_no_byte(handler, tmp_path, built):
    first = _publish(handler, tmp_path)
    assert sorted(built) == sorted([FEB, FBCYL])
    before, built[:] = _files(tmp_path), []
    assert _publish(handler, tmp_path) == first
    assert built == [] and _files(tmp_path) == before


def test_a_changed_game_builds_the_reports_of_its_competition_only(handler, tmp_path, built):
    _publish(handler, tmp_path)
    built[:] = []
    handler.connection.client["BASKETBALL"][FEB].delete_one({})
    manifest = _publish(handler, tmp_path)
    assert built == [FEB]
    index = json.loads((tmp_path / next(e for e in manifest["reports"] if e["collection"] == FBCYL)["file"]).read_text(encoding="utf-8"))
    assert {e["mode"] for e in index["reports"]} == {"own", "rival"}                     # the reused ones are still listed


def test_new_code_of_the_reports_builds_them_again_everywhere(handler, tmp_path, built, monkeypatch):
    _publish(handler, tmp_path)
    built[:] = []
    real = build_cache.section_versions
    monkeypatch.setattr(web_data, "section_versions", lambda modules, *a, **k: {**real(modules, *a, **k), **({"reports": "new"} if "reports" in modules else {})})
    _publish(handler, tmp_path)
    assert sorted(built) == sorted([FEB, FBCYL])


def test_a_report_file_that_is_gone_is_built_again(handler, tmp_path, built):
    index_of = lambda manifest: json.loads((tmp_path / next(e for e in manifest["reports"] if e["collection"] == FEB)["file"]).read_text(encoding="utf-8"))["reports"]
    before = index_of(_publish(handler, tmp_path))
    (tmp_path / before[0]["file"]).unlink()
    built[:] = []
    after = index_of(_publish(handler, tmp_path))
    assert built == [FEB] and [e["sha256"] for e in after] == [e["sha256"] for e in before] and all((tmp_path / e["file"]).is_file() for e in after)


def test_closing_the_beta_seals_every_report_again_without_the_open_scope(handler, tmp_path, built):
    _publish(handler, tmp_path, sealer=ScopedSealer(MASTER, open_access=True))
    built[:] = []
    manifest = _publish(handler, tmp_path, sealer=ScopedSealer(MASTER, open_access=False))
    assert sorted(built) == sorted([FEB, FBCYL])
    index = json.loads((tmp_path / manifest["reports"][0]["file"]).read_text(encoding="utf-8"))
    assert all("abierto" not in [w["scope"] for w in e["wraps"]] for e in index["reports"])


def test_the_scouting_is_not_done_again_without_news_and_is_when_a_cup_of_its_season_changes(handler, tmp_path, scouted):
    seen, service = scouted
    handler.connection.client["BASKETBALL"][CUP].insert_many(games.build_games()[:3])
    _publish(handler, tmp_path, (FEB, CUP), scouting=[FEB], scouting_service=service)
    assert seen and set(seen) == {FEB}
    before, seen[:] = _files(tmp_path), []
    _publish(handler, tmp_path, (FEB, CUP), scouting=[FEB], scouting_service=service)
    assert seen == [] and _files(tmp_path) == before
    handler.connection.client["BASKETBALL"][CUP].delete_one({})                       # a corrected cup game: the cup scope of the scouting reads it
    _publish(handler, tmp_path, (FEB, CUP), scouting=[FEB], scouting_service=service)
    assert set(seen) == {FEB}


def test_a_scouting_whose_season_is_not_all_published_is_always_done(handler, tmp_path, scouted):
    """The cup is in the database but not in the publication: nothing says whether it changed, so the scouting cannot be trusted to the memory."""
    seen, service = scouted
    handler.connection.client["BASKETBALL"][CUP].insert_many(games.build_games()[:3])
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service)
    seen[:] = []
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service)
    assert set(seen) == {FEB}


def test_a_new_catalogue_does_the_scouting_again(handler, tmp_path, scouted, monkeypatch):
    """The category of each rival (``level``) and the gender of the competition come from the catalogue."""
    from src.local_data import report_index

    seen, service = scouted
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service)
    seen[:] = []
    monkeypatch.setattr(report_index, "catalogue_digest", lambda: "another catalogue")
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service)
    assert set(seen) == {FEB}


def test_the_log_tells_reports_images_and_scouting_apart_and_says_what_was_reused(handler, tmp_path, scouted):
    _seen, service = scouted
    first, second = [], []
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service, on_section=lambda *call: first.append(call))
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service, on_section=lambda *call: second.append(call))
    assert {(c, s, r) for c, s, _, r in first if s in ("reports", "scouting")} == {(FEB, "reports", False), (FEB, "scouting", False)}
    assert {(c, s, r) for c, s, _, r in second if s in ("reports", "scouting")} == {(FEB, "reports", True), (FEB, "scouting", True)}


def test_a_partial_refresh_does_not_take_the_season_of_a_scouting_as_complete_with_the_fingerprints_it_kept(handler, tmp_path, scouted):
    """Review of #1246: a refresh of FEB alone (``keep_others``) kept the old fingerprint of the cup and took it as read now, so a cup corrected since was not seen by the scouting."""
    seen, service = scouted
    handler.connection.client["BASKETBALL"][CUP].insert_many(games.build_games()[:3])
    _publish(handler, tmp_path, (FEB, CUP), scouting=[FEB], scouting_service=service)
    handler.connection.client["BASKETBALL"][CUP].delete_one({})                       # corrected, and not published now
    seen[:] = []
    _publish(handler, tmp_path, (FEB,), scouting=[FEB], scouting_service=service, keep_others=True)
    assert set(seen) == {FEB}
