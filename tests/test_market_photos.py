"""The photo of a player of Talent from the most recent source (#1274; decisions of 01/12 and 04/12/2026).

The photo of a FEB person is the one of the most recent source among his FEB rosters (the photo of FEB, which Talent shows as always: ``playerPhoto.ts``) and the external players linked to him (FIBA by
the id of the player, ACB from its game page; #1232); FEB goes first on a tie. Only when an external one wins it is published: downloaded, reduced and kept in the store of images shared with
Analytics (#1273), never linked to the CDN of another site from the browser. ``talent-data`` says it in ``photos``: ``SHARDS`` sealed files by the CRC-32 of the person, as ``persons``, each
``{format, shard, photos: {person_id: {media, key, type, sha, source, season}}}``. The real game is a game of the EuroBasket 2025 (``tests/fixtures/fiba/123004``).
"""
import gzip
import io
import json
from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from src.external.fiba_canonical import to_canonical
from src.external.fiba_page import parse_game
from src.live_prep.package_scopes import open_sealed, scope_key
from src.live_prep.package_sealing import ScopedSealer
from src.local_data.images_source import Source
from src.local_data.media_store import MediaStore, open_media
from src.market.external_bio import external_bio
from src.market.persons_publish import shard_of
from src.market.photos_publish import photo_urls, seal_photos

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SECRET = "photos-secret"
PERSON = "feb:777"


@pytest.fixture(scope="module")
def game():
    return to_canonical(parse_game(gzip.decompress((FIXTURES / "fiba" / "123004.flight.gz").read_bytes()).decode("utf-8")))


@pytest.fixture(scope="module")
def whelan(game):
    return next(p for t in game["BOXSCORE"]["TEAM"] for p in t["PLAYER"] if p["id"] == "fiba:197334")


@pytest.fixture(scope="module")
def candidates(game):
    return external_bio([game], {"fiba:197334": PERSON}, "fiba")[PERSON]


FIBA_PHOTO = "https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_197334"


def test_a_linked_player_of_fiba_lends_the_photo_of_his_id(candidates):
    assert [(c["source"], c["season"], c["photo"]) for c in candidates] == [("fiba", "2025", FIBA_PHOTO)]


@pytest.mark.parametrize("feb_seasons, urls", [
    (["2023", "2024"], [FIBA_PHOTO]),          # his last FEB roster is older: the photo of FIBA
    (["2024", "2025"], []),                    # the same season: FEB first, as the rest of the bio; Talent shows the photo of FEB as always
    (["2026"], []),                            # a FEB roster after it
    ([], [FIBA_PHOTO]),                        # no FEB roster read
])
def test_only_an_external_photo_more_recent_than_feb_is_published(candidates, feb_seasons, urls):
    roster = [{"person_id": PERSON, "season": s} for s in feb_seasons]
    assert photo_urls(PERSON, roster, candidates) == urls


def _jpeg():
    out = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(out, "JPEG")
    return out.getvalue()


class _Net(Source):
    """The CDN of the photos: the URLs in ``have`` answer an image; every request is recorded."""

    def __init__(self, have, store):
        super().__init__()
        self.have, self.asked, self.media = have, [], store

    def get(self, url):
        self.asked.append(("get", url))
        return _jpeg() if url in self.have else None

    def length(self, url):
        self.asked.append(("head", url))
        return len(_jpeg()) if url in self.have else None


def _open_shard(out, entry, person):
    file = entry["files"][shard_of(person)]
    envelope = json.loads((out / file["file"]).read_text(encoding="utf-8"))
    return json.loads(open_sealed(envelope, file["wraps"], {"talent": scope_key(SECRET, "talent")}))


def _publish(tmp_path, net, roster, candidates, kept=None, today=date(2026, 12, 5), sealer=None):
    return seal_photos(tmp_path / "out", sealer or ScopedSealer(SECRET, open_access=False), "talent", "players/", kept, [PERSON], roster, {PERSON: candidates}, net, today)


class TestThePublication:
    def test_the_winning_external_photo_goes_to_the_store_and_its_reference_to_the_shard_of_the_person(self, tmp_path, candidates):
        store = MediaStore(tmp_path / "media", SECRET, "talent-data")
        entry = _publish(tmp_path, _Net({FIBA_PHOTO}, store), [{"person_id": PERSON, "season": "2023"}], candidates)
        photo = _open_shard(tmp_path / "out", entry, PERSON)["photos"][PERSON]
        assert (photo["source"], photo["season"], photo["type"]) == ("fiba", "2025", "jpeg")
        assert open_media((tmp_path / "media" / photo["media"]).read_bytes(), photo["key"])[:2] == b"\xff\xd8"
        assert entry["shards"] == 32 and len(entry["files"]) == 32

    def test_a_person_whose_photo_is_the_one_of_feb_is_not_published_and_nobody_is_none(self, tmp_path, candidates):
        store = MediaStore(tmp_path / "media", SECRET, "talent-data")
        net = _Net({FIBA_PHOTO}, store)
        assert _publish(tmp_path, net, [{"person_id": PERSON, "season": "2025"}], candidates) is None and net.asked == []

    def test_an_external_photo_that_is_not_there_is_no_photo_and_feb_stays(self, tmp_path, candidates):
        store = MediaStore(tmp_path / "media", SECRET, "talent-data")
        assert _publish(tmp_path, _Net(set(), store), [{"person_id": PERSON, "season": "2023"}], candidates) is None

    def test_the_next_publication_keeps_it_without_asking_until_the_day_of_the_person(self, tmp_path, candidates):
        from src.local_data.images_export import reread_today

        roster = [{"person_id": PERSON, "season": "2023"}]
        first = _publish(tmp_path, _Net({FIBA_PHOTO}, MediaStore(tmp_path / "media", SECRET, "talent-data")), roster, candidates)
        quiet = next(d for d in (date(2026, 12, 5 + i) for i in range(7)) if not reread_today(PERSON, d))
        net = _Net({FIBA_PHOTO}, MediaStore(tmp_path / "media", SECRET, "talent-data"))
        again = _publish(tmp_path, net, roster, candidates, kept=first, today=quiet)
        assert net.asked == [] and again == first                                        # the same bytes: a shard that says the same keeps its file

    def test_it_is_kept_without_asking_too_when_the_scope_of_the_publication_is_another_1375(self, tmp_path, candidates):
        """The key of a shard is the one of the scope it was sealed for (``talent:<id>``), not of the one of this run: a photo is not asked again because the readers changed."""
        from src.local_data.images_export import reread_today
        from src.market.access import talent_sealer

        roster, quiet = [{"person_id": PERSON, "season": "2023"}], next(d for d in (date(2026, 12, 5 + i) for i in range(7)) if not reread_today(PERSON, d))
        one, other = (talent_sealer(ScopedSealer(SECRET, open_access=False), [], {}) for _ in range(2))
        first = _publish(tmp_path, _Net({FIBA_PHOTO}, MediaStore(tmp_path / "media", SECRET, "talent-data")), roster, candidates, sealer=one)
        net = _Net({FIBA_PHOTO}, MediaStore(tmp_path / "media", SECRET, "talent-data"))
        again = _publish(tmp_path, net, roster, candidates, kept=first, today=quiet, sealer=other)
        assert one.scope != other.scope and net.asked == [] and [f["sha256"] for f in again["files"]] == [f["sha256"] for f in first["files"]]


class TestTheResultForTheCoverageReport:
    """``on_result(expected, photos, missing)``: who should have an external photo, who has it published and whose candidate URLs could not be had (#1314)."""

    def _run(self, tmp_path, net, roster, candidates):
        seen = {}
        seal_photos(tmp_path / "out", ScopedSealer(SECRET, open_access=False), "talent", "players/", None, [PERSON], roster, {PERSON: candidates}, net, date(2026, 12, 5),
                    on_result=lambda expected, photos, missing: seen.update(expected=expected, photos=photos, missing=missing))
        return seen

    def test_a_published_photo_is_expected_and_published(self, tmp_path, candidates):
        seen = self._run(tmp_path, _Net({FIBA_PHOTO}, MediaStore(tmp_path / "media", SECRET, "talent-data")), [{"person_id": PERSON, "season": "2023"}], candidates)
        assert seen["expected"] == [PERSON] and list(seen["photos"]) == [PERSON] and seen["missing"] == {}

    def test_an_external_photo_that_is_not_there_is_expected_missing_and_not_published(self, tmp_path, candidates):
        seen = self._run(tmp_path, _Net(set(), MediaStore(tmp_path / "media", SECRET, "talent-data")), [{"person_id": PERSON, "season": "2023"}], candidates)
        assert seen["expected"] == [PERSON] and seen["photos"] == {} and seen["missing"] == {PERSON: [FIBA_PHOTO]}

    def test_a_person_whose_photo_is_the_one_of_feb_is_not_expected(self, tmp_path, candidates):
        seen = self._run(tmp_path, _Net({FIBA_PHOTO}, MediaStore(tmp_path / "media", SECRET, "talent-data")), [{"person_id": PERSON, "season": "2025"}], candidates)
        assert seen == {"expected": [], "photos": {}, "missing": {}}


class TestExpectedCountsASourceWithoutAPhoto:
    """CodeRabbit on #1318: a person whose most recent source is external but gives no photo URL (an ACB bio without logo) is a hole of the coverage, not nobody."""

    def _expected(self, tmp_path, roster_season, candidates):
        seen = {}
        seal_photos(tmp_path / "out", ScopedSealer(SECRET, open_access=False), "talent", "players/", None, [PERSON], [{"person_id": PERSON, "season": roster_season}], {PERSON: candidates},
                    _Net(set(), MediaStore(tmp_path / "media", SECRET, "talent-data")), date(2026, 12, 5), on_result=lambda expected, photos, missing: seen.update(expected=expected, photos=photos, missing=missing))
        return seen

    def test_a_more_recent_external_source_with_no_photo_is_expected_and_has_no_url(self, tmp_path):
        seen = self._expected(tmp_path, "2023", [{"source": "acb", "season": "2025"}])
        assert seen == {"expected": [PERSON], "photos": {}, "missing": {}}

    @pytest.mark.parametrize("roster_season, candidate_season", [("2025", "2025"), ("2026", "2025"), ("2023", "")])
    def test_an_older_or_equal_source_or_one_without_season_is_not_a_hole(self, tmp_path, roster_season, candidate_season):
        assert self._expected(tmp_path, roster_season, [{"source": "acb", "season": candidate_season}])["expected"] == []
