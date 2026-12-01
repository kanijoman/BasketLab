"""The play-by-play analysis of the external sources (#1101, point 2): their games keep ``DERIVED`` (exact possessions, points by origin, periods, situations and timeouts) as the FEB and FBCYL
ones do, so ``web-data-ext`` publishes the ``derived`` section and the web offers «Análisis pbp». The refresh computes it for every new or changed game and, once, for the games archived without it
(or with an older version); a light game (no play-by-play) has nothing to compute.

The whole chain on real FEB games badged as FIBA (``FixtureSource``): refresh -> archive -> publication.
"""
import json
from datetime import timedelta

import pytest
from db_helpers import new_mock_db
from market_helpers import FixtureSource
from mongomock_handler import mongomock_handler
from test_web_data_ext import NAME, NOW, _catalogue, _open, _publish

from src.external import registry
from src.external.refresh import refresh_source
from src.local_data.archive import MANIFEST, dump_archive, load_archive
from src.pbp.game_derived import DERIVED_VERSION, derive_game_fields


@pytest.fixture(autouse=True)
def clean_registry():
    saved = dict(registry.SOURCES)
    registry.SOURCES.clear()
    yield
    registry.SOURCES.clear()
    registry.SOURCES.update(saved)


@pytest.fixture()
def handler():
    return mongomock_handler()


def _archive(tmp_path):
    return tmp_path / "archive-ext" / "fiba"


def _stored(tmp_path):
    db = new_mock_db("ARCHIVED")
    load_archive(_archive(tmp_path), db)
    return db[NAME]


def _refresh(tmp_path, cat, source, now=NOW):
    registry.SOURCES.clear()
    registry.register(source)
    return refresh_source("fiba", cat, new_mock_db("BASKETBALL"), tmp_path / "archive-ext", now)


def _derivable(doc):
    try:
        return derive_game_fields(doc) is not None
    except Exception:  # noqa: BLE001 - the 12 games of the fixture league have a box the analysis cannot read (they carry a DERIVED of their own)
        return False


def _analysable(collection):
    return [d for d in collection.find({}) if _derivable(d)]


def test_the_archive_keeps_the_derived_of_every_game_with_play_by_play(tmp_path):
    cat = _catalogue(tmp_path, "fiba")
    _refresh(tmp_path, cat, FixtureSource("fiba"))
    games = _analysable(_stored(tmp_path))
    assert games
    for doc in games:
        assert doc["DERIVED"]["v"] == DERIVED_VERSION
        assert doc["DERIVED"] == derive_game_fields(doc)
        assert {t["id"] for t in doc["DERIVED"]["TEAM"]} == {str(t["id"]) for t in doc["HEADER"]["TEAM"]}


def test_a_game_archived_without_derived_gets_it_in_the_next_refresh_and_another_refresh_changes_nothing(tmp_path):
    cat = _catalogue(tmp_path, "fiba")
    _refresh(tmp_path, cat, FixtureSource("fiba"))
    db = new_mock_db("OLD")
    load_archive(_archive(tmp_path), db)
    db[NAME].update_many({}, {"$unset": {"DERIVED": ""}})                                       # an archive written before #1101
    db[NAME].update_one({"PLAYBYPLAY": {"$exists": True}}, {"$set": {"DERIVED": {"v": DERIVED_VERSION - 1, "TEAM": []}}})   # and one of an older version
    dump_archive(db, _archive(tmp_path), light=lambda _name: False, only=[NAME], allow_shrink=False)
    assert all("DERIVED" not in d or d["DERIVED"]["v"] < DERIVED_VERSION for d in _stored(tmp_path).find({}))

    _refresh(tmp_path, cat, FixtureSource("fiba", docs=[]), NOW + timedelta(days=1))           # nothing new from the source
    games = _analysable(_stored(tmp_path))
    assert games and all(d["DERIVED"] == derive_game_fields(d) for d in games)
    before = (_archive(tmp_path) / MANIFEST).read_bytes()
    _refresh(tmp_path, cat, FixtureSource("fiba", docs=[]), NOW + timedelta(days=2))
    assert json.loads((_archive(tmp_path) / MANIFEST).read_bytes())["collections"] == json.loads(before)["collections"]


def test_the_publication_of_a_source_has_the_play_by_play_analysis_of_its_games(tmp_path, handler):
    cat = _catalogue(tmp_path, "fiba")
    _refresh(tmp_path, cat, FixtureSource("fiba"))
    manifest = _publish(tmp_path, handler, cat)
    [entry] = [e for e in manifest["derived"] if e["collection"] == NAME]
    derived = _open(tmp_path, entry)
    assert derived["games"] == len(_analysable(_stored(tmp_path))) and derived["rows"]
    assert all(team["id"].startswith("fiba:") for row in derived["rows"] for team in row["teams"])
