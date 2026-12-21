"""Is the database up to date with the FEB calendar? (production data went stale vs a local copy)"""
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

from db_helpers import new_mock_db

from src.scraper.calendar_parser import parse_calendar
from src.services.data_freshness_service import DataFreshnessService
from src.services.match_schedule_service import MatchScheduleService

HTML = (Path(__file__).parent / "fixtures" / "feb_calendar_snippet.html").read_bytes()
CAL = parse_calendar(HTML)
RESULT_CODES = [m.code for m in CAL if m.kind == "result"]  # 2524697..99 played in round 1
COMPETITIONS = [{"name": "LF CHALLENGE", "results_url": "https://baloncestoenvivo.feb.es/calendario.aspx?g=67&t=2026&nm=lfchallenge"}]


def _db(codes, dates=None, meta=True):
    games = new_mock_db()["LF_CHALLENGE_2026"]
    if codes:
        games.insert_many([{"_id": int(c), "_competition": "LF CHALLENGE", "_season": "2026",
                            "HEADER": {"starttime": (dates or {}).get(c, "04-10-2026 - 14:00")}} for c in codes])
    metas = new_mock_db()["COLLECTION_META"]
    if meta:
        metas.insert_one({"_id": "LF_CHALLENGE_2026", "competition_url": COMPETITIONS[0]["results_url"]})
    db = MagicMock()
    db.repository.connection.get_collection.side_effect = lambda name: metas if name == "COLLECTION_META" else games
    return db


def _svc(db, calendar=CAL):
    schedule = MatchScheduleService(db, fetch_calendar=lambda u: calendar, competitions=lambda: COMPETITIONS)
    return DataFreshnessService(db, schedule)


class TestGroupOfTheCollection:
    def test_the_check_compares_the_collection_with_the_calendar_of_its_group_regression(self):
        """Bug (#449): the check read the page of the competition, which shows ONE group; the collection of another group of the same competition
        (2ª FEB B) was compared with the matches of the first one and the Atlas refresh went red for matches that are not of its group."""
        db = _db(RESULT_CODES, meta=False)
        db.repository.connection.get_collection("COLLECTION_META").insert_one(
            {"_id": "LF_CHALLENGE_2026", "competition_url": COMPETITIONS[0]["results_url"], "season_value": "2026", "group_value": "90000"})
        other_group = [m for m in CAL if m.kind == "result"][:1]
        schedule = MatchScheduleService(db, fetch_calendar=lambda u: CAL, competitions=lambda: COMPETITIONS,
                                        fetch_group_calendar=lambda url, season, group: other_group if group == "90000" else CAL)
        r = DataFreshnessService(db, schedule).check("LF_CHALLENGE_2026")
        assert r["calendar_results"] == 1 and r["up_to_date"] is True


class TestCheck:
    def test_up_to_date_when_every_played_match_is_stored(self):
        r = _svc(_db(RESULT_CODES)).check("LF_CHALLENGE_2026")
        assert r["up_to_date"] is True and r["missing_codes"] == [] and r["games_in_db"] == 3 and r["calendar_results"] == 3

    def test_lists_the_played_matches_missing_from_the_database(self):
        r = _svc(_db(RESULT_CODES[:1])).check("LF_CHALLENGE_2026")
        assert r["up_to_date"] is False and r["missing_codes"] == RESULT_CODES[1:]

    def test_an_empty_collection_is_stale_if_matches_were_played(self):
        r = _svc(_db([])).check("LF_CHALLENGE_2026")
        assert r["missing_codes"] == RESULT_CODES and r["games_in_db"] == 0 and r["last_game"] is None

    def test_unplayed_matches_are_not_missing(self):
        r = _svc(_db(RESULT_CODES)).check("LF_CHALLENGE_2026")
        assert not set(r["missing_codes"]) & {m.code for m in CAL if m.kind == "scheduled"}

    def test_reports_the_date_of_the_latest_stored_game(self):
        dates = {RESULT_CODES[0]: "03-10-2026 - 18:00", RESULT_CODES[1]: "04-10-2026 - 14:00", RESULT_CODES[2]: "02-10-2026 - 20:00"}
        r = _svc(_db(RESULT_CODES, dates)).check("LF_CHALLENGE_2026")
        assert r["last_game"] == "2026-10-04T14:00"

    def test_a_calendar_failure_is_a_warning_not_an_error(self):
        db = _db(RESULT_CODES)

        def boom(url):
            raise ConnectionError("feb down")

        svc = DataFreshnessService(db, MatchScheduleService(db, fetch_calendar=boom, competitions=lambda: COMPETITIONS))
        r = svc.check("LF_CHALLENGE_2026")
        assert r["up_to_date"] is None and "calendario" in r["warning"].lower()

    def test_unknown_calendar_is_reported(self):
        db = _db(RESULT_CODES, meta=False)
        svc = DataFreshnessService(db, MatchScheduleService(db, fetch_calendar=lambda u: CAL, competitions=lambda: []))
        assert svc.check("LF_CHALLENGE_2026")["up_to_date"] is None

    def test_fbcyl_is_not_supported(self):
        r = _svc(_db([])).check("FBCYL_1A_2026")
        assert r["up_to_date"] is None and "FEB" in r["warning"]


class TestMissingSince:
    def test_a_missing_result_is_dated_by_the_latest_game_of_its_round_we_have_regression(self):
        """#950: the calendar shows a played match with its score, not its date (the parser leaves ``start`` empty for every result), so ``missing_since`` was always None and the
        week of #902 never came: on 16/11/2026, four matches of 2022-23 and 2023-24 that FEB has no boxscore for (loaded with the historic batch) kept every refresh red. A missing
        result is dated by the latest of the games of its round that we have (a round is played in a weekend)."""
        assert all(m.start is None for m in CAL if m.kind == "result"), "what the calendar gives: the score of a played match, no date"
        present = RESULT_CODES[:-1]
        db = _db(present, dates={present[0]: "03-10-2026 - 18:00", present[1]: "04-10-2026 - 12:30"})
        r = _svc(db).check("LF_CHALLENGE_2026")
        missing = RESULT_CODES[-1]
        assert r["missing_codes"] == [missing]
        assert r["missing_since"] == {missing: "2026-10-04T12:30"}

    def test_a_missing_round_is_dated_no_later_than_the_first_later_round_we_have_regression(self):
        """#1385: the 2020-21 groups of Tercera FEB lack their FIRST rounds in the database (FEB answers "no data" for them) while the later rounds are stored. A round with no game
        of ours stayed undated, so its matches were never forgiven and every refresh went red. Rounds are played in calendar order: its matches are played before the later round, so
        that round's date bounds them from above, and if that date is more than a week old so are they."""
        calendar = [m for m in CAL if m.round_index == 1] + [replace(m, kind="result", score="70-60", start=None) for m in CAL if m.round_index == 2]
        later = [m.code for m in calendar if m.round_index == 2]
        r = _svc(_db(later, dates={c: "10-10-2026 - 20:30" for c in later}), calendar).check("LF_CHALLENGE_2026")
        assert r["missing_codes"] == RESULT_CODES
        assert r["missing_since"] == {c: "2026-10-10T20:30" for c in RESULT_CODES}

    def test_a_missing_round_before_no_stored_round_stays_undated(self):
        """With no later round of ours there is no bound: a missing round at the end of the season stays undated (and red)."""
        calendar = [m for m in CAL if m.round_index == 1] + [replace(m, kind="result", score="70-60", start=None) for m in CAL if m.round_index == 2]
        r = _svc(_db([]), calendar).check("LF_CHALLENGE_2026")
        assert {c: r["missing_since"][c] for c in RESULT_CODES} == {c: None for c in RESULT_CODES}

    def test_a_missing_result_of_a_round_we_have_nothing_of_stays_undated(self):
        """Without a game of its round there is nothing to date it by: it stays missing (the refresh does not forgive what it cannot date)."""
        r = _svc(_db([])).check("LF_CHALLENGE_2026")
        assert set(r["missing_codes"]) == set(RESULT_CODES)
        assert r["missing_since"] == {c: None for c in RESULT_CODES}

    def test_and_the_score_the_calendar_shows_for_each_of_them(self):
        """#902: a missing match listed with 0-2 or 2-0 is a forfeit, and the refresh needs the score to know it."""
        db = _db(RESULT_CODES[:-1])
        r = _svc(db).check("LF_CHALLENGE_2026")
        missing = RESULT_CODES[-1]
        assert r["missing_score"] == {missing: next(m.score for m in CAL if m.code == missing)}
