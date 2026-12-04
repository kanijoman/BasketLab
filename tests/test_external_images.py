"""The individual scouting of an external team (#1101, point 4; decisions of 01/12/2026): ``web-data-ext`` publishes the images of its teams as ``web-data`` does for FEB (``mode: images``), with
the bio of the most recent source: the date of birth and the HIGHEST height of the player's own games and, when he is linked to a FEB person (``identity_link``, in memory), of that person's
FEB rosters; the photo is the one of the most recent source (#1232): his own (the CDN of FIBA by his id) for the season of the competition and the linked FEB person's for his last roster, the next
one when the first cannot be had. The external sources have no crest URL.

The whole chain on a real game of FIBA (``tests/fixtures/fiba``) and a FEB roster of one of its players: refresh -> archive -> publication. The download of the images is the network boundary.
"""
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from db_helpers import new_mock_db
from market_helpers import FixtureSource
from mongomock_handler import mongomock_handler

from src.external import registry
from src.external.fiba_canonical import to_canonical as fiba_canonical
from src.external.fiba_page import parse_game as parse_fiba
from src.external.publish import publish_external
from src.external.refresh import refresh_source
from src.live_prep.package_scopes import open_sealed, scope_key
from src.live_prep.package_sealing import ScopedSealer
from src.services.competition_catalogue import load_catalogue

FIXTURES = Path(__file__).parent / "fixtures"
SECRET = "images-secret"


class _NoImages:
    """The images as the publication downloads them: none answers (the test reads the URLs it asked for)."""

    def __init__(self):
        self.asked = []

    def get(self, url):
        self.asked.append(url)
        return None

    def length(self, url):
        return None


@pytest.fixture(autouse=True)
def clean_registry():
    saved = dict(registry.SOURCES)
    registry.SOURCES.clear()
    yield
    registry.SOURCES.clear()
    registry.SOURCES.update(saved)


def _game():
    return fiba_canonical(parse_fiba(gzip.decompress((FIXTURES / "fiba" / "123004.flight.gz").read_bytes()).decode("utf-8")))


def _player(game):
    return next(p for t in game["BOXSCORE"]["TEAM"] for p in t["PLAYER"] if p.get("birth") and p.get("height") and float(p.get("min") or 0) > 0)


def _published(tmp_path):
    game = _game()
    player = _player(game)
    entry = {"competition": "FIBA test", "season_label": "2025/2026", "season_value": "2025", "league": "fiba", "division": "Top", "gender": game.get("_gender") or "M", "fiba": {"event": "fiba-test"}}
    path = tmp_path / "competitions.json"
    path.write_text(json.dumps({"competitions": [entry]}), encoding="utf-8")
    cat = load_catalogue(path)
    registry.register(FixtureSource("fiba", docs=[game]))
    refresh_source("fiba", cat, new_mock_db("BASKETBALL"), tmp_path / "archive-ext", datetime(2026, 1, 20, tzinfo=timezone.utc))
    rosters = tmp_path / "archive-ext" / "rosters"
    rosters.mkdir(parents=True)
    rosters.joinpath("2024.json").write_text(json.dumps({"format": 1, "season": "2024", "teams": [], "rows": [
        {"person_id": "feb:777", "season": "2024", "team_id": "10", "name": player.get("full_name") or player["name"], "formacion": None, "birth": player["birth"], "nationality": None,
         "position": None, "dorsal": 7, "height": 150}]}), encoding="utf-8")
    fetch = _NoImages()
    manifest = publish_external(tmp_path / "archive-ext", tmp_path / "web-ext", cat, mongomock_handler(), ScopedSealer(SECRET, open_access=True), image_fetch=fetch)
    return game, player, manifest, fetch


def _open(tmp_path, report):
    envelope = json.loads((tmp_path / "web-ext" / report["file"]).read_text(encoding="utf-8"))
    return json.loads(open_sealed(envelope, report["wraps"], {"abierto": scope_key(SECRET, "abierto")}))


def test_every_team_of_an_external_competition_has_its_images_with_the_bio_of_every_source(tmp_path):
    game, player, manifest, fetch = _published(tmp_path)
    [index] = manifest["reports"]
    reports = json.loads((tmp_path / "web-ext" / index["file"]).read_text(encoding="utf-8"))["reports"]
    images = [r for r in reports if r["mode"] == "images"]
    assert {r["team_id"] for r in images} == {str(t["id"]) for t in game["HEADER"]["TEAM"]}
    payload = next(_open(tmp_path, r) for r in images if player["id"] in _open(tmp_path, r)["players"])
    mine = payload["players"][player["id"]]
    assert mine["height"] == f"{max(150, int(player['height']))} cm"                         # the highest of FIBA and the FEB roster (150)
    assert mine["birth_date"] == "/".join(reversed(player["birth"].split("-")))
    fiba_photo = f"https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_{player['id'].split(':')[1]}"
    assert payload["sources"]["players"][player["id"]]["url"] == fiba_photo                  # FIBA (2025) is more recent than the FEB roster (2024)
    assert payload["sources"]["players"][player["id"]]["missing"] == [fiba_photo, "https://imagenes.feb.es/foto.aspx?c=777"]       # none answers: the FEB one was asked after it
    assert payload["logo"] is None and fetch.asked.index(fiba_photo) < fetch.asked.index("https://imagenes.feb.es/foto.aspx?c=777")
    assert not any("imagen.aspx" in url for url in fetch.asked)                                # no crest of the FEB is asked for an external team


def test_a_player_not_linked_to_feb_has_the_bio_and_the_photo_of_his_own_games(tmp_path):
    game, player, manifest, _ = _published(tmp_path)
    [index] = manifest["reports"]
    reports = json.loads((tmp_path / "web-ext" / index["file"]).read_text(encoding="utf-8"))["reports"]
    other = next(p for t in game["BOXSCORE"]["TEAM"] for p in t["PLAYER"] if p["id"] != player["id"] and p.get("height") and float(p.get("min") or 0) > 0)
    payload = next(_open(tmp_path, r) for r in reports if r["mode"] == "images" and other["id"] in _open(tmp_path, r)["players"])
    assert payload["players"][other["id"]]["height"] == f"{int(other['height'])} cm"
    assert payload["sources"]["players"][other["id"]]["url"] == f"https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_{other['id'].split(':')[1]}"


def test_only_the_entry_point_of_the_publication_downloads_the_photos():
    """The publication downloads nothing unless it is asked (the tests and the vectors have no network); ``run_web_data_ext.py`` asks with the real ``Source``."""
    from src.external.team_images import ExternalSource, NoDownload

    assert isinstance(ExternalSource({}, {}, {}).fetch, NoDownload)
    text = (Path(__file__).resolve().parents[1] / "run_web_data_ext.py").read_text(encoding="utf-8")
    assert "image_fetch=Source()" in text
