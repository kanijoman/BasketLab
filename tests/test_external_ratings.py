"""The ratings of the NCAA, of the whole season of the source (#1101, point 3; decision of 01/12/2026): the preview and the simulation of a conference read the Kalman ratings of every Division I
game of its sex and season, published already computed in ``web-data-ext``. A conference competition keeps only the games whose HOME team belongs to it, so on its own it sees a median 83 % of the
games of its teams (55 % the worst) and cannot weigh one conference against another.

The ratings are those of ``live_prep.team_rating`` (the parity with the web is pinned by ``tests/local_vectors/forecast.json``) over the games in the order they were played, with the
home team first: the same that ``forecast/gameLog.buildRatings`` gives over the rows of all the conferences put together. A game against a team that is not Division I has no row for it, so
it is not one of them. Real games of ``tests/fixtures/ncaa``.
"""
import pytest
from db_helpers import new_mock_db
from ncaa_helpers import fixture

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.external.source_ratings import RATINGS_FORMAT, source_ratings
from src.live_prep.team_rating import HOME_PRIOR, HOME_WEIGHT, TeamRatings

MEN = {"NCAA_D1_2026_SEC": ["game_mens_401829197", "game_mens_nond1_401823428"], "NCAA_D1_2026_ACC": ["game_mens_ot_401812120", "game_mens_nameless_dnp_401829462"]}
WOMEN = {"NCAA_D1_W_2026_SEC": ["game_womens_401825641", "game_womens_ot_401827769"]}


def _ncaa(name: str, gender: str):
    return to_canonical(parse_summary(fixture(name)), {"competition": "D1", "season_value": "2025", "season_label": "2025/2026", "gender": gender, "conference": "X"}, {})


@pytest.fixture()
def db():
    database = new_mock_db("RATINGS")
    for groups, gender in ((MEN, "M"), (WOMEN, "F")):
        for collection, games in groups.items():
            database[collection].insert_many([_ncaa(g, gender) for g in reversed(games)])        # stored in no particular order
    return database


def _expected(games):
    """The ratings of the Division I games among ``games``, in the order they were played (the date of the header), home team first."""
    ratings = TeamRatings()
    docs = sorted((_ncaa(g, "M") for g in games), key=lambda d: (d["HEADER"]["starttime"][6:10], d["HEADER"]["starttime"][3:5], d["HEADER"]["starttime"][:2], d["HEADER"]["starttime"][13:]))
    for doc in docs:
        home, away = doc["HEADER"]["TEAM"]
        if home.get("division1") is not False and away.get("division1") is not False:
            ratings.update(home["id"], away["id"], float(home["pts"]) - float(away["pts"]))
    return ratings


def test_the_ratings_of_a_conference_are_those_of_every_division_one_game_of_its_sex_and_season(db):
    payload = source_ratings(db, list(MEN))
    expected = _expected([g for games in MEN.values() for g in games])
    assert payload["format"] == RATINGS_FORMAT and payload["collections"] == sorted(MEN) and payload["games"] == 2
    assert payload["teams"] == {team: [expected.rating(team), expected.variance(team)] for team in ("ncaa:265", "ncaa:2250", "ncaa:2803", "ncaa:2378")}
    assert payload["home"] == {"sum": pytest.approx(HOME_PRIOR * HOME_WEIGHT - 21 + 5), "n": HOME_WEIGHT + 2}


def test_one_conference_alone_does_not_see_the_games_kept_by_another():
    """What the decision fixes: the ratings of the SEC alone know nothing of the game of the ACC."""
    database = new_mock_db("ALONE")
    for collection, games in MEN.items():
        database[collection].insert_many([_ncaa(g, "M") for g in games])
    alone, whole = source_ratings(database, ["NCAA_D1_2026_SEC"]), source_ratings(database, list(MEN))
    assert set(alone["teams"]) < set(whole["teams"]) and "ncaa:2803" in whole["teams"]


def test_the_ratings_do_not_depend_on_the_order_the_games_are_stored_and_a_game_in_two_collections_counts_once(db):
    db["NCAA_D1_2026_ACC"].insert_one({**_ncaa("game_mens_401829197", "M")})                    # the same game kept by two conferences
    again = new_mock_db("AGAIN")
    for collection, games in MEN.items():
        again[collection].insert_many([_ncaa(g, "M") for g in games])
    assert source_ratings(db, list(MEN)) == source_ratings(again, list(MEN))


def test_no_game_is_no_ratings():
    assert source_ratings(new_mock_db("EMPTY"), ["NCAA_D1_2026_SEC"]) is None


# --- the publication: every conference of a sex and season gets the ratings of all of them ----------------------------------------------------------------------------------------------------
class _BySource:
    """ESPN as the refresh asks it: the games of each conference (the home team in it)."""
    name = "ncaa"

    def __init__(self, games):
        self.games = games

    def fetch(self, entry, since, known=frozenset()):
        return [_ncaa(g, entry["gender"]) for g in self.games[entry["conference"]]]


def _catalogue(tmp_path):
    import json

    from src.services.competition_catalogue import load_catalogue

    entries = [{"competition": "D1", "season_label": "2025/2026", "season_value": "2026", "league": "ncaa", "division": "Top", "gender": "M", "conference": conf, "ncaa": {"conference_id": cid}}
               for conf, cid in (("SEC", "29"), ("ACC", "1"))]
    path = tmp_path / "competitions.json"
    path.write_text(json.dumps({"competitions": entries}), encoding="utf-8")
    return load_catalogue(path)


def test_every_conference_publishes_the_ratings_of_the_whole_season_of_its_sex(tmp_path):
    import json
    from datetime import datetime, timezone

    import market_helpers  # noqa: F401  (it puts tests/local_vectors on the path)
    from mongomock_handler import mongomock_handler

    from src.external import registry
    from src.external.publish import publish_external
    from src.external.refresh import refresh_source
    from src.live_prep.package_scopes import open_sealed, scope_key
    from src.live_prep.package_sealing import ScopedSealer

    saved = dict(registry.SOURCES)
    try:
        registry.SOURCES.clear()
        registry.register(_BySource({"SEC": MEN["NCAA_D1_2026_SEC"], "ACC": MEN["NCAA_D1_2026_ACC"]}))
        cat = _catalogue(tmp_path)
        refresh_source("ncaa", cat, new_mock_db("BASKETBALL"), tmp_path / "archive-ext", datetime(2026, 1, 20, tzinfo=timezone.utc))
        manifest = publish_external(tmp_path / "archive-ext", tmp_path / "web-ext", cat, mongomock_handler(), ScopedSealer("secret", open_access=True))
    finally:
        registry.SOURCES.clear()
        registry.SOURCES.update(saved)
    entries = {e["collection"]: e for e in manifest["ratings"]}
    assert set(entries) == set(MEN)
    opened = {name: json.loads(open_sealed(json.loads((tmp_path / "web-ext" / e["file"]).read_text(encoding="utf-8")), e["wraps"], {"abierto": scope_key("secret", "abierto")}))
              for name, e in entries.items()}
    assert opened["NCAA_D1_2026_SEC"]["teams"] == opened["NCAA_D1_2026_ACC"]["teams"]
    assert {"ncaa:265", "ncaa:2803"} <= set(opened["NCAA_D1_2026_SEC"]["teams"])           # a team of each conference
