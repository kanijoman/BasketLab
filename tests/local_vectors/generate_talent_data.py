"""Regenerate ``talent_data/``: a REAL publication of ``publish_talent_data`` over the small leagues of the fixtures (#878).

The contract between the exporter (Python) and the browser (WebCrypto) for BasketLab Talent: the web tests (``frontend/src/market``) read the manifest, open the sealed rows with the open key the
manifest publishes and must find what the exporter produced. Sealing is random, so the directory is committed and only regenerated on demand (``python tests/local_vectors/generate_talent_data.py``);
``tests/test_market_vectors.py`` checks that it still opens and says what the exporter says today. The secret is public on purpose: these are fixtures.
"""
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(Path(__file__).resolve().parent)]

import fbcyl_games  # noqa: E402
import games  # noqa: E402
from mongomock_handler import mongomock_handler  # noqa: E402

from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.local_data.images_source import Source  # noqa: E402
from src.local_data.media_store import MediaStore  # noqa: E402
from src.market.publish import publish_talent_data  # noqa: E402

OUT = Path(__file__).resolve().parent / "talent_data"
MEDIA = Path(__file__).resolve().parent / "talent_media"         # the store of images of these vectors (#1273): what the web tests serve as web-media
SECRET = "vector-master-secret-for-the-talent-tests"
CLUB = "c1ab0000-0000-4000-8000-000000000001"        # the club with access (#1375): the web tests ask the server its key and open the files with it, as when the open key is not published
FEB = "L_F_-2_2025_2026_Liga_Regular_B"
FBCYL = "FBCYL_1ª_FASE-GRUPO_A-1_2026_"
CATALOGUE = [
    {"competition": "L.F.-2", "league": "feb", "level": 3, "gender": "F", "active": True, "packages": True},
    {"league": "fbcyl", "competition": "1ª FASE-GRUPO A-1", "season_value": "2026", "season_label": "2026", "note": "Primera Nacional Femenina, grupo A-1", "active": True,
     "fbcyl": {"competition_id": "7298", "category": "1129", "gender": "F", "territory": "1"}},
]
ROSTER = [
    {"person_id": "feb:10100", "season": "2025", "team_id": "101", "name": "ANA PRUEBA UNO", "birth": "2004-05-06", "height": 178, "position": "Base", "nationality": "ESPAÑA", "formacion": True, "dorsal": 7},
    {"person_id": "feb:10200", "season": "2025", "team_id": "102", "name": "BEA PRUEBA DOS", "birth": "2001-11-20", "height": 185, "position": "Alero", "nationality": "ESPAÑA", "formacion": False, "dorsal": 9},
    {"person_id": "feb:10299", "season": "2025", "team_id": "102", "name": "CARLA PRUEBA TRES", "birth": "2006-02-01", "height": None, "position": None, "nationality": "ESPAÑA", "formacion": True, "dorsal": 21},      # she never played
]

# a linked FBCYL player (#996): her rows say who she is and the profile of Ana puts the two trajectories together; and a person of FEB who had another id (#1407): what was saved with it is still hers
LINKS = {"fbcyl:34004-08": "feb:10100", "feb:10199": "feb:10102"}
# #1401: the review queue, as ``links/<source>.json`` leaves it after the decisions of the staff: what waits (with a candidate who never played, one that already is another player of FBCYL and one with two FEB ids),
# a player of FIBA with no published row, and one decided by the staff, whose only candidate was rejected. And the links of ``LINKS`` as their rules write them (#1413): the profile says why somebody is linked
REVIEW = {
    "feb": {"links": [{"external": "feb:10199", "status": "linked", "feb": "feb:10102", "method": "name+team", "name": "J2. ALPHA", "teams": [["2025", "101"]]}]},
    "fbcyl": {
        "links": [
            {"external": "fbcyl:34004-08", "status": "linked", "feb": "feb:10100", "method": "name+club", "shared": ["DELTA"], "name": "JUGADOR08 DELTA08 PEREZ", "clubs": ["DELTA"]},
            {"external": "fbcyl:34002-01", "status": "review", "feb": None, "method": "name", "shared": [], "name": "JUGADOR01 BRAVO01 PEREZ", "clubs": ["BRAVO"],
             "candidates": [{"feb": "feb:10101", "shared": []}, {"feb": "feb:10299", "shared": ["BRAVO"]}]},
            {"external": "fbcyl:34003-02", "status": "review", "feb": None, "method": "name", "shared": [], "name": "JUGADOR02 CARLOS02 PEREZ", "clubs": ["CARLOS"],
             "candidates": [{"feb": "feb:10100", "shared": []}, {"feb": "feb:10102", "shared": [], "aliases": ["feb:10199"]}]},
            {"external": "fbcyl:34001-04", "status": "review", "feb": None, "method": "name", "shared": [], "name": "JUGADOR04 ALFA04 PEREZ", "clubs": ["ALFA"], "candidates": []},
        ],
        "decisions": [{"external": "fbcyl:34001-04", "feb": "feb:10103", "status": "rejected"}],
    },
    "fiba": {"links": [{"external": "fiba:191093", "status": "review", "feb": None, "method": "birth+name", "shared": [], "name": "BEATRIZ PRUEBA", "birth": "2001-11-20",
                        "candidates": [{"feb": "feb:10200", "shared": ["PRUEBA"]}]}]},
}
# #1274: Bea is linked to a player of FIBA of 2026, more recent than her last FEB roster (2025): Talent publishes the photo of FIBA, from the store of images
FIBA_PHOTO = "https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_191093"
EXTERNAL = {"feb:10200": [{"source": "fiba", "season": "2026", "photo": FIBA_PHOTO}]}


class FixtureImages(Source):
    """The CDN of FIBA for the vectors: the photo of Bea is a small red JPEG (the same bytes every time); anything else is not there."""

    def get(self, url):
        if url != FIBA_PHOTO:
            return None
        import io

        from PIL import Image

        out = io.BytesIO()
        Image.new("RGB", (60, 80), (180, 20, 30)).save(out, "JPEG", quality=80)
        return out.getvalue()

    def length(self, url):
        return None


def fixture_connection():
    handler = mongomock_handler()
    db = handler.connection.client["BASKETBALL"]
    db[FEB].insert_many(games.build_games())
    db["COLLECTION_META"].insert_one({"_id": FEB, "league": "FEB", "competition_label": "L.F.-2", "season_value": "2025", "season_label": "2025/2026", "group_label": "Liga Regular · B"})
    db[FBCYL].insert_many(fbcyl_games.build_games())
    return handler.connection


def publish(out: Path, media: Path) -> dict:
    """The publication of the vectors in ``out``, with its store of images in ``media``."""
    images = FixtureImages()
    images.media = MediaStore(media, SECRET, "talent-data")
    manifest = publish_talent_data(fixture_connection(), out, ScopedSealer(SECRET, open_access=True), [FEB, FBCYL], CATALOGUE, roster_rows=ROSTER, links=LINKS, external_bio=EXTERNAL,
                                   images=images, clubs=[CLUB], review_links=REVIEW)
    images.media.save_index()
    return manifest


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.rmtree(MEDIA, ignore_errors=True)
    manifest = publish(OUT, MEDIA)
    print(f"{len(manifest['competitions'])} competitions written to {OUT}")


if __name__ == "__main__":
    main()
