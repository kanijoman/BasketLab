"""The photos of the players of the external sources (#1232; decision of 01/12/2026: the bio, photo included, is the one of the most recent source).

Where each source has them, measured on 04/12/2026: ACB writes the URL of each player's photo in its game page (``headshotImageUrl``) and the EuroLeague in its box (``images.headshot``), so the
converters keep it in the player of the game, as FEB does (``logo``); ESPN (NCAA) and FIBA keep them in their CDN by the id of the player, so the URL comes from the id and the games already archived
have it too, with no request. A player whose photo is not there answers 404: the next one is tried. The photo of the player is the one of his most recent source among his own games (the season of
the competition) and the FEB person he is linked to (his last FEB roster); on a tie FEB goes first, as in the rest of the bio (``bio.SOURCE_PRIORITY``).
"""
import gzip
from datetime import date
from pathlib import Path

import pytest
from euroleague_helpers import read_game

from src.external.acb_canonical import to_canonical as acb_canonical
from src.external.acb_page import parse_game as parse_acb
from src.external.euroleague_canonical import to_canonical as euroleague_canonical
from src.external.player_photos import own_photo
from src.external.team_images import ExternalSource
from src.local_data.images_export import team_payload

ACB = Path(__file__).resolve().parent / "fixtures" / "acb"
ACB_ENTRY = {"competition": "Liga Endesa", "season_value": "2026", "season_label": "2026/2027", "league": "acb", "gender": "M", "acb": {"competition_id": 1, "edition_id": 91}}
EUROLEAGUE_ENTRY = {"competition": "EuroLeague", "season_value": "2025", "season_label": "2025/2026", "league": "euroleague", "gender": "M", "euroleague": {"competition": "E"}}


def _players(doc):
    return [p for t in doc["BOXSCORE"]["TEAM"] for p in t["PLAYER"]]


class TestTheConvertersKeepThePhotoOfTheirPages:
    def test_acb_keeps_the_photo_of_every_player_of_its_game_page(self):
        import json

        parsed = parse_acb(gzip.decompress((ACB / "105383.estadisticas.flight.gz").read_bytes()).decode("utf-8"), gzip.decompress((ACB / "105383.jugadas.flight.gz").read_bytes()).decode("utf-8"))
        match = next(m for m in json.loads((ACB / "team-matches.json").read_text(encoding="utf-8"))["matches"] if m["id"] == 105383)
        players = _players(acb_canonical(parsed, match, ACB_ENTRY))
        assert all(p["logo"].startswith("https://static.acb.com/media/") for p in players)
        luwawu = next(p for p in players if p["id"] == "acb:30003351")
        assert luwawu["logo"] == "https://static.acb.com/media/PRO/00/00/93/56/66/0000935666_5-6_01.jpg"

    def test_the_euroleague_keeps_the_headshot_of_its_box(self):
        players = _players(euroleague_canonical(read_game("E2025_1", "games_E2025", 1), EUROLEAGUE_ENTRY))
        assert len(players) == 24 and all(p["logo"].startswith("https://media-cdn.cortextech.io/") for p in players)


@pytest.mark.parametrize("league, gender, player, game_photo, url", [
    ("ncaa", "M", "ncaa:4432175", None, "https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/4432175.png"),
    ("ncaa", "F", "ncaa:4433402", None, "https://a.espncdn.com/i/headshots/womens-college-basketball/players/full/4433402.png"),
    ("fiba", "F", "fiba:191093", None, "https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_191093"),
    ("acb", "M", "acb:30003351", "https://static.acb.com/x.jpg", "https://static.acb.com/x.jpg"),
    ("euroleague", "M", "euroleague:P1", "https://media-cdn.cortextech.io/y.png", "https://media-cdn.cortextech.io/y.png"),
    ("acb", "M", "acb:1", None, None),                                                    # a page that gave no photo: none
])
def test_the_photo_of_a_player_of_each_source(league, gender, player, game_photo, url):
    assert own_photo(league, gender, player, game_photo) == url


FIBA_PHOTO = "https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_191093"
FEB_PHOTO = "https://imagenes.feb.es/foto.aspx?c=777"
ENTRIES = {"FIBA_EuroLeague_Women_2026_": {"league": "fiba", "gender": "F", "season_value": "2026"}, "FIBA_EuroLeague_Women_2025_": {"league": "fiba", "gender": "F", "season_value": "2025"},
           "NCAA_D1_2025_SEC": {"league": "ncaa", "gender": "F", "season_value": "2025"}}


def _source(feb_seasons, fetch=None):
    bio = {"feb:777": [{"source": "feb", "season": s} for s in feb_seasons]}
    return ExternalSource({}, {"fiba:191093": "feb:777"}, bio, fetch, ENTRIES)


@pytest.mark.parametrize("feb_seasons, order", [
    (["2024"], [FIBA_PHOTO, FEB_PHOTO]),                     # her last FEB roster is older: the FIBA photo first, the FEB one if FIBA has none
    (["2024", "2026"], [FEB_PHOTO, FIBA_PHOTO]),             # the same season: FEB first, as the rest of the bio
    ([], [FIBA_PHOTO, FEB_PHOTO]),                           # a person with no roster read: her own source first
])
def test_the_most_recent_source_gives_the_photo_and_the_others_follow(feb_seasons, order):
    assert _source(feb_seasons).photo_urls("FIBA_EuroLeague_Women_2026_", "fiba:191093", None) == order


def test_a_player_not_linked_has_the_photo_of_his_own_source_alone():
    assert ExternalSource({}, {}, {}, None, ENTRIES).photo_urls("FIBA_EuroLeague_Women_2026_", "fiba:1", None) == ["https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_1"]


class _Images:
    """The CDN of the photos: the URLs in ``have`` answer an image, the rest nothing (a 404); every request is recorded."""

    def __init__(self, have):
        self.have, self.asked = have, []

    def get(self, url):
        self.asked.append(("get", url))
        if url not in self.have:
            return None
        from io import BytesIO

        from PIL import Image

        out = BytesIO()
        Image.new("RGB", (300, 400), "white").save(out, "JPEG")
        return out.getvalue()

    def length(self, url):
        self.asked.append(("head", url))
        return 1234 if url in self.have else None


TEAM = {"name": "Casademont Zaragoza", "logo": None, "players": {"fiba:191093": {"name": "Laia Flores", "no": "10", "photo": None}}}


def _payload(fetch, previous=None, today=date(2026, 12, 5)):
    return team_payload("FIBA_EuroLeague_Women_2026_", "fiba:72868", TEAM, previous or {}, _source(["2024"], fetch), today=today)


class TestTheDownload:
    def test_a_photo_that_is_not_there_gives_way_to_the_next_one(self):
        fetch = _Images({FEB_PHOTO})
        payload = _payload(fetch)
        assert payload["players"]["fiba:191093"]["photo"].startswith("data:image/jpeg;base64,")
        assert payload["sources"]["players"]["fiba:191093"]["url"] == FEB_PHOTO and payload["sources"]["players"]["fiba:191093"]["missing"] == [FIBA_PHOTO]
        assert [u for _, u in fetch.asked] == [FIBA_PHOTO, FEB_PHOTO]

    def test_a_photo_that_was_not_there_is_not_asked_again_until_the_day_of_the_team(self):
        first = _payload(_Images({FEB_PHOTO}))
        quiet = next(d for d in (date(2026, 12, 5 + i) for i in range(7)) if not __import__("src.local_data.images_export", fromlist=["reread_today"]).reread_today("fiba:72868", d))
        fetch = _Images({FEB_PHOTO})
        again = _payload(fetch, previous=first, today=quiet)
        assert again["players"]["fiba:191093"]["photo"] == first["players"]["fiba:191093"]["photo"]
        assert FIBA_PHOTO not in [u for _, u in fetch.asked]                         # kept as missing: no request to a photo that is not there

    def test_on_the_day_of_the_team_it_is_asked_again_and_wins_when_it_appears(self):
        first = _payload(_Images({FEB_PHOTO}))
        day = next(d for d in (date(2026, 12, 5 + i) for i in range(7)) if __import__("src.local_data.images_export", fromlist=["reread_today"]).reread_today("fiba:72868", d))
        again = _payload(_Images({FEB_PHOTO, FIBA_PHOTO}), previous=first, today=day)
        assert again["sources"]["players"]["fiba:191093"]["url"] == FIBA_PHOTO and "missing" not in again["sources"]["players"]["fiba:191093"]      # nothing missing: nothing written

    def test_no_photo_anywhere_is_no_photo_and_the_preferred_url_is_said(self):
        payload = _payload(_Images(set()))
        assert payload["players"]["fiba:191093"]["photo"] is None
        assert payload["sources"]["players"]["fiba:191093"]["url"] == FIBA_PHOTO and payload["sources"]["players"]["fiba:191093"]["missing"] == [FIBA_PHOTO, FEB_PHOTO]


def test_only_the_newest_season_of_a_source_publishes_its_own_photos():
    """Decision of 04/12/2026: the photos of the sources only in the competitions of the newest season of each one, as FEB (each photo is ≈ 10 KB in its sealed file: ≈ 120 MB for every
    external competition). An older one keeps what it had: the photo of the linked FEB person. The newest season is per source: the NCAA has only 2025 published."""
    source = _source(["2024"])
    assert source.photo_urls("FIBA_EuroLeague_Women_2025_", "fiba:191093", None) == [FEB_PHOTO]
    assert ExternalSource({}, {}, {}, None, ENTRIES).photo_urls("FIBA_EuroLeague_Women_2025_", "fiba:1", None) == []
    assert ExternalSource({}, {}, {}, None, ENTRIES).photo_urls("NCAA_D1_2025_SEC", "ncaa:4433402", None) == ["https://a.espncdn.com/i/headshots/womens-college-basketball/players/full/4433402.png"]
