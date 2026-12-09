"""The crest and the photos of a team, published for the DOCX of the individual scouting (#717, 17a).

The FEB is replaced by a fake that answers images made here, counts what is asked of it and announces the size of each (a ``HEAD``): the publication must download what is new, keep what
did not change (the same size) and scrape the identity of a player once.
"""
import base64
import io
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from PIL import Image

from db_helpers import new_mock_db
from src.live_prep.package_scopes import open_sealed, scope_key
from src.live_prep.package_sealing import ScopedSealer
from src.local_data.images_export import (
    LOGO_HEIGHT, PHOTO_HEIGHT, Source, current_season_collections, reduce_logo, reduce_photo, seal_images, team_payload, team_sources)

COLLECTION = "PRIMERA_FEB_2026_2027_Liga_Regular_Unico"
MASTER = "a-master-secret-for-the-tests"


def png(width, height, colour=(200, 30, 30, 255)) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (width, height), colour).save(out, format="PNG")
    return out.getvalue()


def jpeg(width, height) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (20, 90, 200)).save(out, format="JPEG")
    return out.getvalue()


class FakeFeb(Source):
    def __init__(self, images, identities=None, photos=None, crests=None, trajectories=None):
        self.images, self.identities = dict(images), identities or {}
        self.trajectories, self.trajectory_asks = trajectories or {}, []                 # player id -> the lines of its Trayectoria; absent = the page cannot be had
        self.photos, self.crests = photos or {}, crests or {}                      # FBCYL: the photo URL of a player uuid, the crest URL of a team id
        self.gets, self.heads, self.scrapes, self.lookups = [], [], [], []

    def get(self, url):
        self.gets.append(url)
        return self.images.get(url)

    def length(self, url):
        self.heads.append(url)
        return len(self.images[url]) if url in self.images else None

    def identity(self, team_id, player_id):
        self.scrapes.append((team_id, player_id))
        return self.identities.get(player_id, (None, None))

    def trajectory(self, team_id, player_id):
        self.trajectory_asks.append((team_id, player_id))
        return self.trajectories.get(player_id)

    def photo_url(self, uuid):
        self.lookups.append(("photo", uuid))
        return self.photos.get(uuid)

    def team_logo_url(self, team_id):
        self.lookups.append(("crest", team_id))
        return self.crests.get(str(team_id))


URLS = {"logo1": "https://img/logo1", "p11": "https://img/p11", "p12": "https://img/p12", "logo2": "https://img/logo2", "p21": "https://img/p21"}
IMAGES = {URLS["logo1"]: png(400, 400), URLS["p11"]: png(600, 800), URLS["p12"]: jpeg(300, 400), URLS["logo2"]: png(300, 300, (10, 10, 200, 255)), URLS["p21"]: jpeg(250, 350)}
IDENTITIES = {"11": ("05/03/1998", "198 cm"), "12": ("17/11/2001", "185 cm"), "21": (None, "190 cm")}


def games():
    def game(i):
        return {"_id": i, "HEADER": {"TEAM": [{"id": "1", "name": "ALFA", "logo": URLS["logo1"]}, {"id": "2", "name": "BRAVO", "logo": URLS["logo2"]}]},
                "BOXSCORE": {"TEAM": [
                    {"id": "1", "PLAYER": [{"id": "11", "no": "4", "name": "A. UNO", "logo": URLS["p11"]}, {"id": "12", "no": "7", "name": "B. DOS", "logo": URLS["p12"]}]},
                    {"id": "2", "PLAYER": [{"id": "21", "no": "9", "name": "C. TRES", "logo": URLS["p21"]}, {"id": "22", "no": "3", "name": "D. SIN FOTO", "logo": ""}]}]}}
    return [game(1), game(2)]


@pytest.fixture()
def collection():
    col = new_mock_db("v")[COLLECTION]
    col.insert_many(games())
    return col


def decode(data_url):
    return Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1])))


def test_a_photo_is_a_small_jpeg_on_white_and_a_crest_a_small_png_that_keeps_its_transparency():
    photo = reduce_photo(png(600, 800, (255, 0, 0, 0)))                                        # a PNG photo with transparency
    image = Image.open(io.BytesIO(photo))
    assert image.format == "JPEG" and image.height == PHOTO_HEIGHT and image.width == 150 and len(photo) < len(png(600, 800))
    assert image.convert("RGB").getpixel((5, 5)) == (255, 255, 255) or min(image.convert("RGB").getpixel((5, 5))) > 240          # transparent over white
    logo = Image.open(io.BytesIO(reduce_logo(png(400, 400, (10, 20, 30, 0)))))
    assert logo.format == "PNG" and logo.height == LOGO_HEIGHT and logo.mode == "RGBA" and logo.getpixel((5, 5))[3] == 0
    assert reduce_photo(b"not an image") is None and reduce_logo(b"") is None
    assert Image.open(io.BytesIO(reduce_photo(jpeg(80, 100)))).height == 100                    # a small one is not enlarged


def test_the_sources_of_a_team_are_read_from_the_last_game_and_those_without_players_are_left_out(collection):
    teams = team_sources(collection)
    assert sorted(teams) == ["1", "2"] and teams["1"]["name"] == "ALFA" and teams["1"]["logo"] == URLS["logo1"]
    assert teams["2"]["players"]["22"]["photo"] is None and teams["1"]["players"]["11"] == {"name": "A. UNO", "no": "4", "photo": URLS["p11"]}


def test_the_first_publication_downloads_everything_and_scrapes_the_identity_of_every_player(collection):
    feb = FakeFeb(IMAGES, IDENTITIES)
    payload = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, feb)
    assert sorted(feb.gets) == sorted([URLS["logo1"], URLS["p11"], URLS["p12"]]) and feb.heads == [] and sorted(feb.scrapes) == [("1", "11"), ("1", "12")]
    assert decode(payload["logo"]).height == LOGO_HEIGHT and decode(payload["players"]["11"]["photo"]).format == "JPEG"
    assert payload["players"]["11"] | {"photo": None} == {"name": "A. UNO", "no": "4", "photo": None, "birth_date": "05/03/1998", "height": "198 cm", "alta": None, "baja": None}
    assert payload["sources"]["players"]["11"] == {"url": URLS["p11"], "size": len(IMAGES[URLS["p11"]]), "page": list(IDENTITIES["11"])}     # what the page said, kept apart (review of #1234)


def test_the_next_one_only_asks_the_size_of_what_it_has_and_downloads_nothing_if_it_is_the_same_regression(collection):
    """Bug it prevents: downloading ~300 photos on every publication (the FEB honours no conditional request, so the size of a HEAD is the only cheap sign of a change)."""
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES))
    feb = FakeFeb(IMAGES, IDENTITIES)
    again = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, feb, today=_day("1", True))
    assert again == first and feb.gets == [] and feb.scrapes == []
    assert sorted(feb.heads) == sorted([URLS["logo1"], URLS["p11"], URLS["p12"]])


def test_an_image_whose_size_changed_a_new_player_and_a_new_photo_url_are_downloaded_and_nothing_else(collection):
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES))
    changed = {**IMAGES, URLS["p11"]: png(600, 801, (10, 200, 10, 255))}                                         # the FEB replaced the photo of 11
    feb = FakeFeb(changed, IDENTITIES)
    sources = team_sources(collection)["1"]
    sources["players"]["13"] = {"name": "E. NUEVO", "no": "1", "photo": "https://img/p13"}   # a signing
    sources["players"]["12"]["photo"] = "https://img/p12b"                                    # a new URL for 12
    feb.images.update({"https://img/p13": jpeg(200, 300), "https://img/p12b": jpeg(220, 320)})
    again = team_payload(COLLECTION, "1", sources, first, feb, today=_day("1", True))
    assert sorted(feb.gets) == sorted([URLS["p11"], "https://img/p13", "https://img/p12b"]) and feb.scrapes == [("1", "13")]
    assert again["players"]["11"]["photo"] != first["players"]["11"]["photo"] and again["logo"] == first["logo"]


def test_what_cannot_be_had_is_left_out_without_failing_and_is_asked_again_next_time(collection):
    feb = FakeFeb({URLS["logo1"]: IMAGES[URLS["logo1"]], URLS["p12"]: b"corrupt"}, {})
    payload = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, feb, today=_day("1", False))      # not the real day: whether the team is due changes what is read, and the test failed on some weekdays
    assert payload["logo"] and payload["players"]["11"]["photo"] is None and payload["players"]["12"]["photo"] is None       # missing, and not an image
    assert payload["players"]["11"]["birth_date"] is None
    feb2 = FakeFeb(IMAGES, IDENTITIES)
    healed = team_payload(COLLECTION, "1", team_sources(collection)["1"], payload, feb2, today=_day("1", True))
    assert healed["players"]["11"]["photo"] and URLS["p11"] in feb2.gets and URLS["logo1"] not in feb2.gets


def test_a_player_without_a_photo_url_has_no_photo_and_no_download(collection):
    feb = FakeFeb(IMAGES, IDENTITIES)
    payload = team_payload(COLLECTION, "2", team_sources(collection)["2"], {}, feb)
    assert payload["players"]["22"]["photo"] is None and sorted(feb.gets) == sorted([URLS["logo2"], URLS["p21"]])
    assert payload["players"]["21"]["birth_date"] is None and payload["players"]["21"]["height"] == "190 cm"


def test_only_the_competitions_of_the_newest_season_of_each_league_are_published():
    names = ["PRIMERA_FEB_2025_2026_Liga_Regular_Unico", "PRIMERA_FEB_2026_2027_Liga_Regular_Unico", "COPA_ESPANA_2026_2027_FASE_DE_GRUPOS_A", "COPA_ESPANA_2025_2026_Play-offs_Final",
             "FBCYL_1ª_FASE-GRUPO_A-1_2026_", "FBCYL_1ª_FASE-GRUPO_A-1_2025_", "SEGUNDA_FEB_2026_2027_Liga_Regular_A", "SIN_TEMPORADA"]
    assert current_season_collections(names) == {"PRIMERA_FEB_2026_2027_Liga_Regular_Unico", "COPA_ESPANA_2026_2027_FASE_DE_GRUPOS_A", "SEGUNDA_FEB_2026_2027_Liga_Regular_A", "FBCYL_1ª_FASE-GRUPO_A-1_2026_"}
    assert current_season_collections(["FBCYL_X_2025_"]) == {"FBCYL_X_2025_"}                      # FBCYL's season is the single year: its newest does not depend on FEB's
    assert current_season_collections([]) == set()


FBCYL = "FBCYL_1ª_FASE-GRUPO_A-1_2026_"
FB_URLS = {"crest101": "https://cdn/crest101.png", "ph1": "https://s3/ph1.jpg", "ph2": "https://s3/ph2.jpg"}
FB_IMAGES = {FB_URLS["crest101"]: png(300, 300), FB_URLS["ph1"]: jpeg(300, 400), FB_URLS["ph2"]: jpeg(260, 360)}


@pytest.fixture()
def fbcyl():
    """Two FBCYL games: a uuid is the stable key of a player (his ``actorId`` changes from game to game) and some appearances come without it."""
    col = new_mock_db("f")[FBCYL]

    def game(i, actor):
        return {"uuid": f"g{i}", "stats": {"teams": [
            {"teamIdIntern": 900 + i, "teamIdExtern": 101, "name": "ALFA ", "players": [
                {"uuid": "u1", "actorId": actor, "name": "A. UNO", "dorsal": "4"}, {"uuid": "u2", "actorId": actor + 1, "name": "B. DOS", "dorsal": "7"},
                {"uuid": None, "actorId": actor + 2, "name": "C. SIN UUID", "dorsal": "9"}]},
            {"teamIdIntern": 950 + i, "teamIdExtern": 102, "name": "BRAVO", "players": [{"uuid": "u3", "actorId": actor + 5, "name": "D. TRES", "dorsal": "1"}]}]}}
    col.insert_many([game(1, 10), game(2, 20)])
    return col


def test_fbcyl_sources_are_read_from_the_stats_by_uuid_and_those_without_uuid_are_left_out(fbcyl):
    teams = team_sources(fbcyl)
    assert sorted(teams) == ["101", "102"] and teams["101"]["name"] == "ALFA" and teams["101"]["logo"] is None and teams["101"]["fbcyl"] is True
    assert teams["101"]["players"] == {"u1": {"name": "A. UNO", "no": "4", "photo": None}, "u2": {"name": "B. DOS", "no": "7", "photo": None}}


def test_fbcyl_asks_the_esb_for_the_crest_and_for_the_photo_of_each_uuid_and_has_no_identity_to_scrape(fbcyl):
    feb = FakeFeb(FB_IMAGES, photos={"u1": FB_URLS["ph1"], "u2": FB_URLS["ph2"]}, crests={"101": FB_URLS["crest101"]})
    payload = team_payload(FBCYL, "101", team_sources(fbcyl)["101"], {}, feb)
    assert sorted(feb.lookups) == [("crest", "101"), ("photo", "u1"), ("photo", "u2")] and feb.scrapes == []
    assert decode(payload["logo"]).height == LOGO_HEIGHT and decode(payload["players"]["u1"]["photo"]).format == "JPEG"
    assert payload["players"]["u1"] == {"name": "A. UNO", "no": "4", "photo": payload["players"]["u1"]["photo"], "birth_date": None, "height": None, "alta": None, "baja": None}
    assert payload["sources"]["players"]["u2"] == {"url": FB_URLS["ph2"], "size": len(FB_IMAGES[FB_URLS["ph2"]])}


def test_fbcyl_the_next_publication_asks_again_where_the_photo_is_but_downloads_only_what_changed_regression(fbcyl):
    """The ESB is the only place that says which photo a uuid has now, so it is asked every time; the image is downloaded only if its size changed."""
    first = team_payload(FBCYL, "101", team_sources(fbcyl)["101"], {}, FakeFeb(FB_IMAGES, photos={"u1": FB_URLS["ph1"], "u2": FB_URLS["ph2"]}, crests={"101": FB_URLS["crest101"]}))
    changed = {**FB_IMAGES, FB_URLS["ph1"]: png(300, 401, (10, 200, 10, 255))}
    feb = FakeFeb(changed, photos={"u1": FB_URLS["ph1"], "u2": "https://s3/ph2-new.jpg"}, crests={"101": FB_URLS["crest101"]})
    feb.images["https://s3/ph2-new.jpg"] = jpeg(100, 140)
    again = team_payload(FBCYL, "101", team_sources(fbcyl)["101"], first, feb, today=_day("101", True))
    assert sorted(feb.gets) == sorted([FB_URLS["ph1"], "https://s3/ph2-new.jpg"]) and feb.scrapes == []
    assert again["logo"] == first["logo"] and again["players"]["u1"]["photo"] != first["players"]["u1"]["photo"]


def test_fbcyl_a_player_without_photo_and_a_team_without_crest_are_left_blank_without_failing(fbcyl):
    payload = team_payload(FBCYL, "101", team_sources(fbcyl)["101"], {}, FakeFeb(FB_IMAGES, photos={"u1": FB_URLS["ph1"]}))
    assert payload["logo"] is None and payload["players"]["u2"]["photo"] is None and payload["players"]["u1"]["photo"]


def test_each_team_is_sealed_for_the_competition_and_the_clubs_and_an_unchanged_team_keeps_its_bytes(collection, tmp_path):
    sealer = ScopedSealer(MASTER, open_access=False)
    feb = FakeFeb(IMAGES, IDENTITIES)
    entries = seal_images(collection, COLLECTION, tmp_path, sealer, {}, "images/", feb)
    assert [(e["team_id"], e["mode"]) for e in entries] == [("1", "images"), ("2", "images")] and all(e["file"].startswith("images/") for e in entries)
    scopes = {w["scope"] for w in entries[0]["wraps"]}
    assert scopes == {f"competicion:{COLLECTION}", "club:1", "club:2"}
    opened = json.loads(open_sealed(json.loads((tmp_path / entries[0]["file"]).read_text(encoding="utf-8")), entries[0]["wraps"], {f"competicion:{COLLECTION}": scope_key(MASTER, f"competicion:{COLLECTION}")}))
    assert opened["team"] == "ALFA" and opened["players"]["11"]["birth_date"] == "05/03/1998"
    bytes_before = {e["file"]: (tmp_path / e["file"]).read_bytes() for e in entries}
    again = FakeFeb(IMAGES, IDENTITIES)
    old = {(e["collection"], e["team_id"], "images", None): e for e in entries}
    second = seal_images(collection, COLLECTION, tmp_path, sealer, old, "images/", again, today=_day("1", True))
    assert again.gets == [] and again.scrapes == [] and [e["file"] for e in second] == [e["file"] for e in entries]
    assert all((tmp_path / e["file"]).read_bytes() == bytes_before[e["file"]] for e in second)          # sealing is random: the same file, not a new seal
    assert Path(tmp_path / entries[0]["file"]).stat().st_size < 60_000


def line(team, alta="2026-09-01", baja=None, season="26/27"):
    return {"season": season, "category": "1FEB", "team_id": team, "alta": alta, "baja": baja}


def test_the_alta_and_the_baja_of_the_line_of_his_team_are_published_and_other_teams_lines_are_ignored(collection):
    trajectories = {"11": [line("0", baja="2025-01-31", season="25/26"), line("1", alta="2026-09-03", baja="2026-11-10")], "12": [line("1")]}
    payload = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES, trajectories=trajectories))
    assert (payload["players"]["11"]["alta"], payload["players"]["11"]["baja"]) == ("2026-09-03", "2026-11-10")
    assert (payload["players"]["12"]["alta"], payload["players"]["12"]["baja"]) == ("2026-09-01", None)


def _day(team_id, due):
    """A day on which the pages of the team are (``due``) or are not read again."""
    from src.local_data.images_export import reread_today

    return next(d for d in (date(2026, 11, 1) + timedelta(days=i) for i in range(7)) if reread_today(team_id, d) is due)


def test_a_baja_that_appears_later_is_published_the_identity_is_scraped_once_but_the_trajectory_is_read_again_regression(collection):
    """Bug it prevents: the identity is scraped once, so a baja that came after the first publication would never be seen."""
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1")], "12": [line("1")]}))
    assert first["players"]["11"]["baja"] is None
    feb = FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1", baja="2026-11-20")], "12": [line("1")]})
    again = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, feb, today=_day("1", True))
    assert again["players"]["11"]["baja"] == "2026-11-20" and again["players"]["12"]["baja"] is None
    assert feb.scrapes == [] and sorted(feb.trajectory_asks) == [("1", "11"), ("1", "12")]


def test_the_pages_of_a_team_are_read_once_a_week_not_on_every_publication_1085(collection):
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1")], "12": [line("1")]}), today=_day("1", False))
    feb = FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1", baja="2026-11-20")], "12": [line("1")]})
    quiet = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, feb, today=_day("1", False))
    assert feb.trajectory_asks == [] and quiet["players"]["11"]["baja"] is None                 # not read: the baja shows up on the day of the team
    week = [team_payload(COLLECTION, "1", team_sources(collection)["1"], first, FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1", baja="2026-11-20")]}), today=date(2026, 11, 1) + timedelta(days=i)) for i in range(7)]
    assert sum(p["players"]["11"]["baja"] == "2026-11-20" for p in week) == 1                     # exactly one day of seven


def test_the_day_is_spread_between_teams_so_their_files_do_not_all_change_together():
    from src.local_data.images_export import reread_today

    days = {next(d for d in range(7) if reread_today(str(team), date(2026, 11, 1) + timedelta(days=d))) for team in range(900000, 900040)}
    assert len(days) >= 5


def test_a_player_the_last_publication_did_not_have_is_read_whatever_the_day_regression(collection):
    """Bug it prevents: a signing on a day the team is not read would show with no alta, so his missed games before arriving would count."""
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1")]}), today=_day("1", False))
    first["players"].pop("12")
    feb = FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1")], "12": [line("1", alta="2026-11-18")]})
    again = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, feb, today=_day("1", False))
    assert feb.trajectory_asks == [("1", "12")] and again["players"]["12"]["alta"] == "2026-11-18"


def test_a_page_that_cannot_be_had_keeps_what_was_known_and_never_invents_a_baja(collection):
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("1", baja="2026-11-10")]}))
    again = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, FakeFeb(IMAGES, IDENTITIES), today=_day("1", True))        # no page for anyone now
    assert again["players"]["11"]["baja"] == "2026-11-10" and again["players"]["12"]["baja"] is None


def test_a_player_without_a_line_for_his_team_has_neither_alta_nor_baja(collection):
    payload = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES, trajectories={"11": [line("9")]}))
    assert payload["players"]["11"]["alta"] is None and payload["players"]["11"]["baja"] is None


# ---- #1135: about 20,000 HEAD to the FEB on every run (48 runs a week), with no stop when it fails -------------------------------------------------------------------------------
def test_on_a_day_that_is_not_the_teams_the_images_it_has_are_not_asked_for_1135(collection):
    """The size of an image is asked on the day of its team (``reread_today``, the same as its pages), not on every run."""
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES))
    feb = FakeFeb(IMAGES, IDENTITIES)
    again = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, feb, today=_day("1", False))
    assert feb.heads == [] and feb.gets == [] and again == first


def test_a_change_of_the_roster_checks_every_image_of_the_team_whatever_the_day_1135(collection):
    """Review of #1246: #1135 says «on the day of the team OR when the roster changes». A signing is downloaded and the images of the others are checked too (the photo of 11 changed)."""
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES))
    feb = FakeFeb({**IMAGES, URLS["p11"]: png(600, 801, (10, 200, 10, 255)), "https://img/p13": jpeg(200, 300)}, IDENTITIES)
    sources = team_sources(collection)["1"]
    sources["players"]["13"] = {"name": "E. NUEVO", "no": "1", "photo": "https://img/p13"}
    again = team_payload(COLLECTION, "1", sources, first, feb, today=_day("1", False))
    assert sorted(feb.heads) == sorted([URLS["logo1"], URLS["p11"], URLS["p12"]]) and sorted(feb.gets) == sorted([URLS["p11"], "https://img/p13"])
    assert again["players"]["11"]["photo"] != first["players"]["11"]["photo"] and again["players"]["13"]["photo"]


def test_a_size_the_feb_cannot_say_keeps_the_image_it_had_1135(collection):
    """The HEAD failing (a 500 of the FEB) made it download the image again, which failed too: the photo was lost until the FEB came back."""
    first = team_payload(COLLECTION, "1", team_sources(collection)["1"], {}, FakeFeb(IMAGES, IDENTITIES))
    down = FakeFeb({}, IDENTITIES)                                     # answers nothing
    again = team_payload(COLLECTION, "1", team_sources(collection)["1"], first, down, today=_day("1", True))
    assert again["players"]["11"]["photo"] == first["players"]["11"]["photo"] and again["logo"] == first["logo"] and down.gets == []


def test_the_teams_of_a_competition_share_one_pool_of_requests_1135(collection, tmp_path):
    """Team by team, eight threads each, a team of three images left five idle: the crests of both teams are asked at the same time only if the teams share the pool."""
    import threading

    both = threading.Barrier(2, timeout=5)

    class Crests(FakeFeb):
        def get(self, url):
            if url in (URLS["logo1"], URLS["logo2"]):
                try:
                    both.wait()
                except threading.BrokenBarrierError:
                    return None
            return super().get(url)

    entries = seal_images(collection, COLLECTION, tmp_path, ScopedSealer(MASTER, open_access=False), {}, "images/", Crests(IMAGES, IDENTITIES))
    opened = [json.loads(open_sealed(json.loads((tmp_path / e["file"]).read_text(encoding="utf-8")), e["wraps"], {f"competicion:{COLLECTION}": scope_key(MASTER, f"competicion:{COLLECTION}")})) for e in entries]
    assert all(team["logo"] for team in opened)


class Answer:
    def __init__(self, status, size=10):
        self.status_code, self.headers, self.content = status, {"content-length": str(size)}, b"x" * size

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(str(self.status_code))


def test_a_server_that_answers_500_again_and_again_is_not_asked_any_more_and_the_others_are_1135(monkeypatch):
    """Tercera FEB answered 500 to every image: 57-91 s per group asking for nothing. After ``BREAK_AFTER`` errors in a row from the same server it is not asked again in this run."""
    import requests

    from src.local_data.images_export import BREAK_AFTER

    asked = []

    def head(url, **_kw):
        asked.append(url)
        return Answer(500 if "down" in url else 200)

    monkeypatch.setattr(requests, "head", head)
    monkeypatch.setattr(requests, "get", head)
    source = Source()
    assert [source.length(f"https://down.feb.es/p{i}") for i in range(BREAK_AFTER + 5)] == [None] * (BREAK_AFTER + 5)
    assert len([u for u in asked if "down" in u]) == BREAK_AFTER
    assert source.length("https://up.feb.es/p1") == 10 and source.get("https://down.feb.es/again") is None and asked[-1] == "https://up.feb.es/p1"


def test_missing_images_404_never_cut_a_server_that_answers_1135(monkeypatch):
    """Review of #1246: ``raise_for_status`` raises for a 404 too; ten missing photos must not leave the next good one of the same server unasked."""
    import requests

    from src.local_data.images_export import BREAK_AFTER

    monkeypatch.setattr(requests, "head", lambda url, **_kw: Answer(404 if "missing" in url else 200))
    source = Source()
    assert [source.length(f"https://img.feb.es/missing{i}") for i in range(BREAK_AFTER + 2)] == [None] * (BREAK_AFTER + 2)
    assert source.length("https://img.feb.es/there") == 10


def test_an_answer_between_two_errors_starts_the_count_again_1135(monkeypatch):
    import requests

    from src.local_data.images_export import BREAK_AFTER

    answers = iter([500] * (BREAK_AFTER - 1) + [200] + [500] * (BREAK_AFTER - 1) + [200])
    monkeypatch.setattr(requests, "head", lambda url, **_kw: Answer(next(answers)))
    source = Source()
    found = [source.length("https://flaky.feb.es/p") for _ in range(2 * BREAK_AFTER)]
    assert found[BREAK_AFTER - 1] == 10 and found[-1] == 10                     # never cut: the errors were not in a row


def test_a_conference_publishes_the_images_of_its_members_only_1136(collection, tmp_path):
    """The visitors of other conferences are in the games of a NCAA conference: their images were published too, each wrapped for every club of the competition."""
    entries = seal_images(collection, COLLECTION, tmp_path, ScopedSealer(MASTER, open_access=False), {}, "images/", FakeFeb(IMAGES, IDENTITIES), members=["1"])
    assert [e["team_id"] for e in entries] == ["1"] and {w["scope"] for w in entries[0]["wraps"]} == {f"competicion:{COLLECTION}", "club:1"}
