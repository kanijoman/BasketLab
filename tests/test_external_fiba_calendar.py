"""The calendar of a FIBA competition (#1233; decision of 04/12/2026: the EuroLeague Women 2026/27 is the case it is built for).

The real page of the event of the EuroLeague Women 2026/27, captured on 04/12/2026 (``tests/fixtures/fiba/euroleague-women-26-27``): eight qualifiers, a first group phase of four groups of four (A-D, played),
a second one of two groups of six (E = the first three of A and B, F = those of C and D) that starts on 16/12 with its kick-offs not fixed yet, then play-ins and a Final Six whose teams are not known.
In the second phase only the games between teams of different groups of origin are played (18 per group): those between two teams of the same group of origin are carried over from the first one, so each
group of the second phase is a whole league of six (30 games), the one the preview and the simulation read. The knockouts are not in it (no playoffs, by decision).
* The refresh keeps the listing of the events that still have games to play (``archive-ext/fiba/schedule.json``): the page of the event it asks for anyway, no request more.
* The publication makes the calendar of the group phase being played; an event with nothing to play has none.
"""
import json
from datetime import datetime, timezone

import pytest

import market_helpers  # noqa: F401  (it puts tests/local_vectors on the path)

from db_helpers import new_mock_db
from fiba_helpers import Clock, Site, flight, html_of
from mongomock_handler import mongomock_handler

from src.external import registry
from src.external.fiba_calendar import event_calendar
from src.external.fiba_client import FibaClient
from src.external.fiba_page import parse_event_games
from src.external.fiba_source import FibaSource
from src.external.publish import publish_external
from src.external.refresh import refresh_source
from src.live_prep.package_sealing import ScopedSealer
from src.services.competition_catalogue import external_collections, load_catalogue

NOW = datetime(2026, 12, 4, 7, 0, tzinfo=timezone.utc)
EVENT, SUMMER = "euroleague-women-26-27", "fiba-u18-eurobasket-2025"
CLUB = {"competition": "EuroLeague Women", "season_label": "2026/2027", "season_value": "2026", "league": "fiba", "division": "Senior", "gender": "F", "fiba": {"event": EVENT},
        "label": "FIBA EuroLeague Women"}
YOUTH = {"competition": "U18 EuroBasket", "season_label": "2025", "season_value": "2025", "league": "fiba", "division": "U18", "gender": "M", "category": "formacion", "age_group": "U18",
         "fiba": {"event": SUMMER}, "label": "FIBA U18 EuroBasket"}


def catalogue(tmp_path, *entries):
    path = tmp_path / "competitions.json"
    path.write_text(json.dumps({"competitions": list(entries)}), encoding="utf-8")
    return load_catalogue(path)


def fake_site():
    pages = {f"/en/events/{EVENT}": html_of(flight(EVENT)), f"/en/events/{SUMMER}": html_of(flight(SUMMER)), "/games/135150-ZARAG-BLA": html_of(flight("135150"))}
    return Site(pages, default=__import__("urllib.error").error.HTTPError("u", 404, "Not Found", {}, None))


@pytest.fixture(autouse=True)
def clean_registry():
    saved = dict(registry.SOURCES)
    registry.SOURCES.clear()
    yield
    registry.SOURCES.clear()
    registry.SOURCES.update(saved)


def refreshed(tmp_path, *entries):
    """The daily refresh of fiba against the fake site; returns the catalogue, the mock database and the archive."""
    fake, cat, clock = fake_site(), catalogue(tmp_path, *entries), Clock()
    registry.register(FibaSource(FibaClient(fetch=fake.fetch, sleep=clock.sleep, clock=clock.time)))
    db = new_mock_db("BASKETBALL")
    status = refresh_source("fiba", cat, db, tmp_path / "archive-ext", NOW)
    assert status["ok"] is True, status
    return cat, db, tmp_path / "archive-ext"


@pytest.fixture(scope="module")
def schedule():
    return {"events": {EVENT: [{k: v for k, v in g.items() if k not in ("slug", "number", "postponed")} for g in parse_event_games(flight(EVENT))]}}


@pytest.fixture(scope="module")
def calendar(schedule):
    return event_calendar(schedule, {"fiba": {"event": EVENT}}, "FIBA_EuroLeague_Women_2026_", {})


def by_group(calendar):
    out = {}
    for m in calendar["matches"]:
        out.setdefault(m["group"], []).append(m)
    return out


class TestTheRefreshKeepsTheListing:
    def test_it_keeps_the_listing_of_an_event_with_games_to_play_and_not_that_of_one_already_played(self, tmp_path):
        _cat, _db, archive = refreshed(tmp_path, CLUB, YOUTH)
        kept = json.loads((archive / "fiba" / "schedule.json").read_text(encoding="utf-8"))
        assert list(kept["events"]) == [EVENT] and len(kept["events"][EVENT]) == 110
        game = next(g for g in kept["events"][EVENT] if g["game_id"] == 135211)
        assert (game["phase"]["code"], game["group"], game["timed"], game["finished"]) == ("RS-SR", "E", False, False)


class TestTheCalendarOfTheGroupPhaseBeingPlayed:
    def test_each_group_of_the_second_phase_is_a_whole_league_of_six_with_the_games_carried_over(self, calendar):
        groups = by_group(calendar)
        assert sorted(groups) == ["E", "F"] and calendar["games"] == 60 and calendar["league"] == "fiba" and calendar["ties_allowed"] is False
        for matches in groups.values():
            teams = {m["home"]["id"] for m in matches} | {m["away"]["id"] for m in matches}
            pairs = sorted((m["home"]["id"], m["away"]["id"]) for m in matches)
            assert len(teams) == 6 and len(matches) == 30 and len(set(pairs)) == 30                     # every team at home and away against each of the other five, once
            assert sum(m["kind"] == "result" for m in matches) == 12 and sum(m["kind"] == "scheduled" for m in matches) == 18

    def test_no_knockout_no_qualifier_and_no_game_against_a_team_that_did_not_go_on(self, calendar, schedule):
        listed = {g["game_id"]: g for g in schedule["events"][EVENT]}
        phases = {listed[int(m["code"])]["phase"]["code"] for m in calendar["matches"]}
        assert phases == {"RS-FR", "RS-SR"}

    def test_zaragoza_is_in_group_e_with_its_first_phase_game_against_basket_landes_carried_over(self, calendar):
        game = next(m for m in calendar["matches"] if m["code"] == "135150")
        assert (game["group"], game["kind"], game["score"], game["start"]) == ("E", "result", [76, 75], "2026-10-14T19:00")
        assert (game["home"]["name"], game["away"]["name"]) == ("Casademont Zaragoza", "Basket Landes")
        assert game["match_id"] == "fiba:135150" and game["home"]["id"].startswith("fiba:")

    def test_a_game_whose_kick_off_is_not_fixed_says_its_day_alone(self, calendar):
        game = next(m for m in calendar["matches"] if m["code"] == "135211")
        assert (game["kind"], game["start"], game["score"], game["group"]) == ("scheduled", "2026-12-16", None, "E")

    def test_the_rounds_are_the_weeks_with_games_in_order_from_the_first(self, calendar):
        rounds = sorted({m["round"] for m in calendar["matches"]})
        assert rounds == list(range(1, len(rounds) + 1))
        assert next(m for m in calendar["matches"] if m["code"] == "135211")["round"] > max(m["round"] for m in calendar["matches"] if m["kind"] == "result")
        assert [m["round"] for m in calendar["matches"]] == sorted(m["round"] for m in calendar["matches"])

    def test_the_archive_has_the_last_word_on_a_score(self, schedule):
        changed = event_calendar(schedule, {"fiba": {"event": EVENT}}, "X", {"fiba:135150": [80, 75]})
        assert next(m for m in changed["matches"] if m["code"] == "135150")["score"] == [80, 75]

    def test_the_same_schedule_gives_the_same_calendar(self, schedule, calendar):
        assert json.dumps(event_calendar(schedule, {"fiba": {"event": EVENT}}, "FIBA_EuroLeague_Women_2026_", {})) == json.dumps(calendar)

    @pytest.mark.parametrize("kept", [None, {"events": {}}, {"events": {SUMMER: parse_event_games(flight(SUMMER))}}])
    def test_an_event_that_is_not_kept_or_has_nothing_to_play_has_no_calendar(self, kept):
        event = SUMMER if kept and kept["events"] else EVENT
        assert event_calendar(kept, {"fiba": {"event": event}}, "X", {}) is None


def test_the_whole_chain_publishes_the_calendar_of_the_club_competition_and_none_for_a_tournament_already_played(tmp_path):
    cat, _db, archive = refreshed(tmp_path, CLUB, YOUTH)
    manifest = publish_external(archive, tmp_path / "web-ext", cat, mongomock_handler(), ScopedSealer("fiba-calendar-secret", open_access=True))
    club = next(name for name, entry in external_collections(cat).items() if entry["fiba"]["event"] == EVENT)
    [entry] = manifest["calendar"]                                       # the tournament already played has no game to play: no calendar
    assert (entry["collection"], entry["league"], entry["games"]) == (club, "fiba", 60)


def test_the_vector_the_web_reads_is_what_the_code_makes():
    """``tests/local_vectors/calendar_fiba.json`` (the web tests read it) is the calendar of the real page, as the code makes it today: regenerate it with ``generate_fiba_calendar.py``."""
    from pathlib import Path

    import generate_fiba_calendar

    committed = json.loads((Path(__file__).resolve().parent / "local_vectors" / "calendar_fiba.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(generate_fiba_calendar.build()))


def test_the_euroleague_women_of_the_season_being_played_is_turned_on():
    """Decision of 04/12/2026 (#1233): the competition the calendar is built for is in the refresh, so its preview and its simulation are published."""
    from pathlib import Path

    raw = json.loads((Path(__file__).resolve().parents[1] / "config" / "competitions.json").read_text(encoding="utf-8"))["competitions"]
    [entry] = [e for e in raw if (e.get("fiba") or {}).get("event") == EVENT]
    assert entry["active"] is True and "#1233" in entry["note"]
