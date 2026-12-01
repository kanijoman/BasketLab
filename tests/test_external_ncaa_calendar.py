"""The calendar of the NCAA (#1101, point 3; decision of 01/12/2026): the matches of each conference, played and to play, for the preview and the simulation of its standings.

* ESPN gives them in the scoreboard of each day. The conference games are ``conferenceCompetition``; those of the conference tournament (March) are ``TRNMNT``, the league ones ``STD``: the
  standings count only the league ones (no playoffs).
* The refresh asks every day of the regular season once, again the last 3 days and the next 7 on every run, and the later ones once a week (``NcaaSource.schedule``), within the budget of
  requests of the run, and keeps what it read in ``archive-ext/ncaa/schedule.json``.
* The publication gives each conference the league games between two of its teams (``conference_calendar``): a result with the score of the archive when it has the game, else the one of
  ESPN, and the rest to play. The round is the week of the season.

The client is the fake of ``test_external_ncaa_source`` (the real answers of ``tests/fixtures/ncaa``) and the scoreboard of 08/03/2025 is a real one cut to 4 league and 4 tournament games.
"""
from datetime import date, timedelta

import pytest
from ncaa_helpers import fixture
from test_external_ncaa_source import FakeClient

from src.external.ncaa_calendar import REGULAR_LAST_DAY, conference_calendar
from src.external.ncaa_page import parse_scoreboard
from src.external.ncaa_source import SEASON_FIRST_DAY, NcaaSource

TODAY = date(2026, 1, 14)
FIRST, LAST = date(2025, *SEASON_FIRST_DAY), date(2026, *REGULAR_LAST_DAY)


def _source(today=TODAY, budget=None):
    client = FakeClient(budget=budget)
    return NcaaSource(client, today=lambda: today), client


def _asked(client):
    return [day for kind, _sex, day in client.requests if kind == "scoreboard"]


def test_the_scoreboard_says_which_games_are_of_the_conference_league_and_which_of_its_tournament():
    games = {g["game_id"]: g for g in parse_scoreboard(fixture("scoreboard_mens_20250308"))}
    assert {i for i, g in games.items() if g["tournament"]} == {"401746240", "401744187", "401744105", "401743890"}
    assert all(g["conference_game"] for g in games.values())
    assert not any(g["tournament"] for g in parse_scoreboard(fixture("scoreboard_mens_20260115")))      # an answer without the type of the game is a league one


def test_the_first_run_asks_every_day_of_the_regular_season_once():
    source, client = _source()
    schedule = source.schedule(None, 2025, ["M"])
    assert len(_asked(client)) == (LAST - FIRST).days + 1
    assert schedule["season"] == 2025 and len(schedule["days"]["M"]) == (LAST - FIRST).days + 1
    assert {g["game_id"] for g in schedule["days"]["M"]["2026-01-15"]["games"]} == {"401829197", "401812120"}


def test_the_next_day_only_the_last_three_days_and_the_next_seven_are_asked_again_and_a_week_later_the_rest():
    first, _ = _source()
    schedule = first.schedule(None, 2025, ["M"])
    tomorrow, client = _source(TODAY + timedelta(days=1))
    schedule = tomorrow.schedule(schedule, 2025, ["M"])
    window = [(TODAY + timedelta(days=1 + d)).isoformat() for d in range(-3, 8)]
    assert sorted(_asked(client)) == sorted(window)
    week, client = _source(TODAY + timedelta(days=8))
    week.schedule(schedule, 2025, ["M"])
    later = [d for d in _asked(client) if d > (TODAY + timedelta(days=15)).isoformat()]
    assert later and later[-1] == LAST.isoformat()
    assert not [d for d in _asked(client) if d < (TODAY + timedelta(days=5)).isoformat()]          # the past days are kept as they were read


def test_a_run_whose_budget_is_spent_keeps_what_it_had_and_another_season_starts_again():
    first, _ = _source()
    schedule = first.schedule(None, 2025, ["M"])
    spent, client = _source(TODAY + timedelta(days=8), budget=2)
    again = spent.schedule(schedule, 2025, ["M"])
    assert len(_asked(client)) == 2 and again["days"]["M"].keys() == schedule["days"]["M"].keys() and not spent.complete
    fresh, client = _source(date(2026, 11, 20))
    assert set(fresh.schedule(schedule, 2026, ["M"])["days"]["M"]) >= {"2026-11-20"} and "2026-01-15" not in fresh.schedule(schedule, 2026, ["M"])["days"]["M"]


# --- the calendar of a conference ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def _day(board):
    return {"asked": "2025-03-08", "games": parse_scoreboard(fixture(board))}


@pytest.fixture()
def schedule():
    return {"season": 2024, "days": {"M": {"2025-03-08": _day("scoreboard_mens_20250308")}}}


ENTRY = {"gender": "M", "season_value": "2024", "ncaa": {"conference_id": "23"}}


def _madrid(utc: str) -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return datetime.fromisoformat(utc.replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%dT%H:%M")


def test_a_conference_has_its_league_games_and_not_those_of_its_tournament_nor_of_other_conferences(schedule):
    calendar = conference_calendar(schedule, ENTRY, "NCAA_D1_2025_SEC", {})
    assert sorted(m["code"] for m in calendar["matches"]) == ["401708437", "401729827"]
    assert [m["start"] for m in calendar["matches"]] == sorted(m["start"] for m in calendar["matches"])                  # in the order they are played
    assert calendar["league"] == "ncaa" and calendar["games"] == 2 and calendar["ties_allowed"] is False
    first = next(m for m in calendar["matches"] if m["code"] == "401708437")
    assert first["match_id"] == "ncaa:401708437" and first["kind"] == "result" and first["home"]["id"].startswith("ncaa:") and len(first["score"]) == 2
    assert first["round"] == 1 + (date(2025, 3, 8) - date(2024, *SEASON_FIRST_DAY)).days // 7
    raw = next(g for g in schedule["days"]["M"]["2025-03-08"]["games"] if g["game_id"] == "401708437")["date"]
    assert first["start"] == _madrid(raw)                    # the calendars of the web are in Madrid time (ESPN gives UTC)


def test_a_game_the_archive_has_takes_its_score_and_one_still_to_play_has_none(schedule):
    game = next(g for g in schedule["days"]["M"]["2025-03-08"]["games"] if g["game_id"] == "401708437")
    game["finished"] = False
    for team in game["teams"]:
        team["score"] = None
    by_code = lambda archived: {m["code"]: m for m in conference_calendar(schedule, ENTRY, "NCAA_D1_2025_SEC", archived)["matches"]}["401708437"]  # noqa: E731
    pending = by_code({})
    assert (pending["kind"], pending["score"]) == ("scheduled", None)          # what the calendars of FEB and FBCYL call a match to play
    archived = by_code({"ncaa:401708437": [70, 61]})
    assert (archived["kind"], archived["score"]) == ("result", [70, 61])


def test_no_game_of_the_conference_is_no_calendar(schedule):
    assert conference_calendar(schedule, {**ENTRY, "ncaa": {"conference_id": "999"}}, "X", {}) is None
    assert conference_calendar(None, ENTRY, "X", {}) is None


# --- the whole chain: refresh -> archive (schedule.json) -> publication (calendar/) ---------------------------------------------------------------------------------------------------------
def test_the_refresh_keeps_the_league_games_and_each_conference_has_its_calendar_from_them(tmp_path):
    """The publication puts out the calendar of each conference (#1101, PR B: with it the web offers the preview and the simulation of its standings)."""
    import json
    from datetime import datetime, timezone

    import market_helpers  # noqa: F401  (it puts tests/local_vectors on the path)
    from db_helpers import new_mock_db
    from mongomock_handler import mongomock_handler

    from src.external import registry
    from src.external.publish import calendars, publish_external
    from src.services.competition_catalogue import external_collections as _wanted
    from src.external.refresh import refresh_source
    from src.live_prep.package_sealing import ScopedSealer
    from src.services.competition_catalogue import load_catalogue

    path = tmp_path / "competitions.json"
    path.write_text(json.dumps({"competitions": [{"competition": "D1", "season_label": "2025/2026", "season_value": "2025", "league": "ncaa", "division": "Top", "gender": "M",
                                                  "conference": "WCC", "ncaa": {"conference_id": "29"}}]}), encoding="utf-8")
    cat = load_catalogue(path)
    saved = dict(registry.SOURCES)
    try:
        registry.SOURCES.clear()
        registry.register(NcaaSource(FakeClient(), today=lambda: date(2026, 1, 20)))
        refresh_source("ncaa", cat, new_mock_db("BASKETBALL"), tmp_path / "archive-ext", datetime(2026, 1, 20, tzinfo=timezone.utc))
        manifest = publish_external(tmp_path / "archive-ext", tmp_path / "web-ext", cat, mongomock_handler(), ScopedSealer("secret", open_access=True))
        handler = mongomock_handler()
        from src.local_data.archive import load_archive
        load_archive(tmp_path / "archive-ext" / "ncaa", handler.connection.client["BASKETBALL"])
        built = calendars(tmp_path / "archive-ext", handler.connection.client["BASKETBALL"], list(_wanted(cat)), _wanted(cat))
    finally:
        registry.SOURCES.clear()
        registry.SOURCES.update(saved)
    kept = json.loads((tmp_path / "archive-ext" / "ncaa" / "schedule.json").read_text(encoding="utf-8"))
    assert all(g["conference_game"] and not g["tournament"] for day in kept["days"]["M"].values() for g in day["games"])
    [entry] = manifest["calendar"]
    assert entry["league"] == "ncaa" and entry["games"] == len(next(iter(built.values()))["matches"])
    [calendar] = built.values()
    [match] = [m for m in calendar["matches"] if m["code"] == "401829197"]
    assert (match["kind"], match["score"]) == ("result", [65, 86])          # the score of the archive (home first)
    assert {m["home"]["id"] for m in calendar["matches"]} <= {"ncaa:265", "ncaa:2250"} | {m["away"]["id"] for m in calendar["matches"]}
