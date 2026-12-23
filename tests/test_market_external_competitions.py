"""The games of FIBA and NCAA are competitions of Talent like the FEB ones (#1330): the same unit (competition + season, groups together, never mixed), read from the catalogue
because the external collections have no ``COLLECTION_META``. A conference of the NCAA is a GROUP of its division, not a competition."""
from src.market.competitions import competitions_of

CATALOGUE = [
    {"league": "ncaa", "competition": "D1 Men", "season_value": "2026", "season_label": "2026/2027", "division": "D1", "gender": "M", "conference": "SEC", "label": "NCAA D1 Men · Southeastern Conference", "ncaa": {"conference_id": "23"}},
    {"league": "ncaa", "competition": "D1 Men", "season_value": "2026", "season_label": "2026/2027", "division": "D1", "gender": "M", "conference": "ACC", "ncaa": {"conference_id": "2"}},
    {"league": "ncaa", "competition": "D1 Women", "season_value": "2026", "season_label": "2026/2027", "division": "D1", "gender": "F", "conference": "SEC", "ncaa": {"conference_id": "23"}},
    {"league": "ncaa", "competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "division": "D1", "gender": "M", "conference": "SEC", "ncaa": {"conference_id": "23"}},
    {"league": "fiba", "competition": "U18 EuroBasket", "season_value": "2026", "season_label": "2026", "division": "U18", "gender": "F", "label": "FIBA U18 EuroBasket", "fiba": {"event": "x"}},
]
NAMES = ["NCAA_D1_Men_2026_SEC", "NCAA_D1_Men_2026_ACC", "NCAA_D1_Women_2026_SEC", "NCAA_D1_Men_2025_SEC", "FIBA_U18_EuroBasket_2026_"]


def _found():
    found, unknown = competitions_of(NAMES, {}, CATALOGUE)
    return {c.key: (c, [m for m in members]) for c, members in found.items()}, unknown


def test_the_conferences_of_a_division_are_the_groups_of_one_competition_and_men_women_and_seasons_are_never_mixed():
    found, unknown = _found()
    assert unknown == [] and sorted(found) == ["fiba|u18eurobasket|2026", "ncaa|d1men|2025", "ncaa|d1men|2026", "ncaa|d1women|2026"]
    men = found["ncaa|d1men|2026"]
    assert [(m.collection, m.group) for m in men[1]] == [("NCAA_D1_Men_2026_ACC", "ACC"), ("NCAA_D1_Men_2026_SEC", "SEC")]
    assert (men[0].league, men[0].competition, men[0].season, men[0].season_label) == ("ncaa", "NCAA D1 Men", "2026", "2026/2027")


def test_a_fiba_event_is_a_competition_with_one_group_and_its_source_as_league():
    competition, members = _found()[0]["fiba|u18eurobasket|2026"]
    assert (competition.league, competition.competition, competition.season) == ("fiba", "FIBA U18 EuroBasket", "2026") and [m.collection for m in members] == ["FIBA_U18_EuroBasket_2026_"]


def test_an_external_collection_the_catalogue_does_not_know_is_unknown_not_guessed():
    found, unknown = competitions_of(["NCAA_D1_Men_2030_SEC"], {}, CATALOGUE)
    assert found == {} and unknown == ["NCAA_D1_Men_2030_SEC"]


# --- the publication of the rows (a REAL NCAA game through the real converter, as web-data-ext's vectors) ---
import json  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import mongomock  # noqa: E402
import pymongo  # noqa: E402
import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

from ncaa_helpers import fixture  # noqa: E402
from src.external.ncaa_canonical import to_canonical  # noqa: E402
from src.external.ncaa_page import parse_summary  # noqa: E402
from src.live_prep.package_scopes import open_sealed, scope_key  # noqa: E402
from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.market.contract import validate_talent_manifest  # noqa: E402
from src.market.publish import publish_talent_data  # noqa: E402

MASTER = "a-master-secret-for-the-tests"
SEC = "NCAA_D1_Men_2026_SEC"


@pytest.fixture()
def connection(monkeypatch):
    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    from src.database import shared_handler as _shared

    _shared.shared_handler.cache_clear()
    handler = _shared.shared_handler()
    game = to_canonical(parse_summary(fixture("game_mens_401829197")), CATALOGUE[0], {})
    handler.connection.client["BASKETBALL"][SEC].insert_one(game)
    yield handler.connection
    _shared.shared_handler.cache_clear()


def _open(out, entry):
    envelope = json.loads((out / entry["file"]).read_text(encoding="utf-8"))
    return json.loads(open_sealed(envelope, entry["wraps"], {w["scope"]: scope_key(MASTER, w["scope"]) for w in entry["wraps"]}))


def _publish(connection, out, **kw):
    return publish_talent_data(connection, out, ScopedSealer(MASTER, open_access=False), [SEC], CATALOGUE, **kw)


def test_an_ncaa_game_is_published_as_a_competition_with_the_ids_of_its_source(connection, tmp_path):
    manifest = _publish(connection, tmp_path)
    validate_talent_manifest(manifest)
    (entry,) = manifest["competitions"]
    assert (entry["key"], entry["league"], entry["gender"], entry["groups"]) == ("ncaa|d1men|2026", "ncaa", "M", ["SEC"])
    rows = _open(tmp_path, entry)["rows"]
    assert rows and all(r["person_id"].startswith("ncaa:") and r["person_id"].count(":") == 1 and r["team_id"].startswith("ncaa:") for r in rows)       # the id carries its prefix once
    assert all(r["league"] == "ncaa" and r["minutes"] > 0 and r["games"] == 1 for r in rows)


def test_a_linked_ncaa_player_says_who_she_is_and_the_identities_list_her_competition(connection, tmp_path):
    first = _open(tmp_path / "a", _publish(connection, tmp_path / "a")["competitions"][0])["rows"][0]["person_id"]
    manifest = _publish(connection, tmp_path / "b", links={first: "feb:77"})
    rows = {r["person_id"]: r for r in _open(tmp_path / "b", manifest["competitions"][0])["rows"]}
    assert rows[first]["linked_to"] == "feb:77" and all(r["linked_to"] is None for p, r in rows.items() if p != first)
    identities = _open(tmp_path / "b", manifest["identities"])
    assert identities["links"] == {first: "feb:77"} and identities["by_feb"] == {"feb:77": ["ncaa|d1men|2026"]}


def test_the_shots_of_an_external_player_are_keyed_by_his_own_id_not_prefixed_twice_1330():
    """A shot of an NCAA player (his id already says ``ncaa:``) is under that id and its team, as in the rows, so the profile finds his zones."""
    from src.market.zones import ZONE_ORDER, zone_table

    shot = ("ncaa:59", "ncaa:401", 0.0, 0.0, True, ZONE_ORDER[0])          # (team, player, x, y, made, zone)
    assert list(zone_table([shot], fbcyl=False, source="ncaa")["players"]) == ["ncaa:401|ncaa:59"]


def test_a_fiba_event_keeps_its_year_and_a_club_season_keeps_both_1339():
    """CodeRabbit on #1339: an event of 2026 is «2026», not «2026/2027» (the season of the clubs is the one that spans two years)."""
    found, _ = competitions_of(NAMES, {}, CATALOGUE)
    labels = {c.key: c.season_label for c in found}
    assert labels["fiba|u18eurobasket|2026"] == "2026" and labels["ncaa|d1men|2026"] == "2026/2027"


def test_the_label_of_one_conference_is_never_the_name_of_the_whole_division_1339(connection, tmp_path):
    """CodeRabbit on #1339: the entry found for ``ncaa|d1men|2026`` is that of ONE conference, whose label names it; the competition says «NCAA D1 Men» by itself. FIBA keeps its own label."""
    manifest = _publish(connection, tmp_path)
    (entry,) = manifest["competitions"]
    assert "competition_label" not in entry and entry["competition"] == "NCAA D1 Men"
    from src.market.publish import _attributes
    from src.market.competitions import competitions_of as found_of

    (fiba,) = [c for c in found_of(["FIBA_U18_EuroBasket_2026_"], {}, CATALOGUE)[0]]
    assert _attributes(fiba, CATALOGUE)["competition_label"] == "FIBA U18 EuroBasket"
