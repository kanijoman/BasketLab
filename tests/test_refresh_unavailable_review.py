"""The monthly review of a match that is «unavailable» (#1390).

A match that failed 6 times over 3 days is set aside and asked once a month (#924). On 23/12/2026 the review of 170 of them came due at once (CE SSAA Mini, 2020-21 and 2021-22: FEB lists them as
played, has no box score of any and, as nothing of their groups is stored, nothing dates them). FEB said "no data" again, the scrape told it as an error, the refresh counted 170 holes and the run
went red, which would hide a real failure. Here the scrape, the refresh state and the comparison with the calendar are the real ones, over mongomock: only the network is a double.
"""
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_feb_recheck import _game, _Handler, _scraper, repo  # noqa: E402,F401  (fixtures)

from src.database import get_collection_name  # noqa: E402
from src.scraper.calendar_parser import CalendarMatch  # noqa: E402
from src.services.competition_refresh import RefreshEntry, needs_attention, refresh_all, to_markdown  # noqa: E402
from src.services.data_freshness_service import DataFreshnessService  # noqa: E402
from src.services.feb_match_ingest import scrape_feb_collection  # noqa: E402
from src.services.match_schedule_service import MatchScheduleService  # noqa: E402
from src.services.refresh_state import load_state  # noqa: E402

ENTRY = {"competition_url": "https://x/calendario.aspx?g=1&t=2021", "season_value": "2021", "group_value": "7", "year": "2021",
         "competition_label": "CE SSAA Mini Fem", "season_label": "2021/2022", "group_label": "EFFINAL 1/2 Final"}
NAME = get_collection_name(ENTRY["competition_label"], ENTRY["season_label"], ENTRY["group_label"])
CODES = ["2265877", "2265878"]                                    # two of the 170
CALENDAR = [CalendarMatch(code=c, kind="result", round_index=1, home_id="1", home_name="A", away_id="2", away_name="B", score="43-38") for c in CODES]      # a real score and no date
FBCYL = RefreshEntry(competition_url="", season_value="2026", competition_label="LIGA UEMC G7242", season_label="2026", year="2026", league="fbcyl",
                     fbcyl={"competition_id": "7242", "category": "1130", "gender": "F", "territory": "1"})

FIRST = datetime(2026, 11, 20, 1, 30)
SIX_REFRESHES = [timedelta(hours=h) for h in (2, 14, 26, 38, 60, 72)]          # the sixth is 3 days after the first: the match becomes unavailable
DUE = FIRST + timedelta(days=3 + 30)                                          # a month after the last failure
FAILURES = pytest.mark.parametrize("answer", [None, RuntimeError("Connection reset")], ids=["no data", "network error"])


def _refresh(repo, moment, answers=None, calendar=CALENDAR):
    """One refresh of the group: ``answers`` is what FEB gives for each match (an exception is raised, nothing is "no data"). Returns the report and the scraper."""
    def fetch(code, session):
        answer = (answers or {}).get(code)
        if isinstance(answer, Exception):
            raise answer
        return answer

    handler = _Handler(repo[0])
    scraper = _scraper({m.code: None for m in calendar})
    scraper.fetch_boxscore.side_effect = fetch
    schedule = MatchScheduleService(handler, fetch_group_calendar=lambda url, season, group: calendar)
    return refresh_all(handler, [RefreshEntry(**ENTRY)], scraper=scraper, freshness=DataFreshnessService(handler, schedule).check, now=lambda: moment), scraper


def _set_aside(repo):
    """The refreshes in which FEB has no data until the matches become unavailable; their reports."""
    return [_refresh(repo, FIRST + after)[0] for after in SIX_REFRESHES]


def _failed(repo, name=NAME):
    return load_state(_Handler(repo[0]), name).get("failed", {})


@FAILURES
def test_a_review_that_fails_again_leaves_the_matches_set_aside_and_the_run_is_not_red_regression(repo, answer):
    _set_aside(repo)
    report, scraper = _refresh(repo, DUE, dict.fromkeys(CODES, answer))
    assert scraper.fetch_boxscore.call_count == 2                             # it was the day of their review
    assert (report[0]["job"]["unavailable"], report[0]["job"]["errors"]) == (CODES, [])
    assert needs_attention(report) is False
    text = to_markdown(report)
    assert f"se piden una vez cada 30 días): {', '.join(CODES)}" in text and "Faltan" not in text
    report, scraper = _refresh(repo, DUE + timedelta(days=29))
    assert scraper.fetch_boxscore.call_count == 0 and needs_attention(report) is False      # the month counts from the review


def test_in_a_review_the_match_that_arrives_is_stored_and_forgotten_and_the_other_stays_set_aside(repo):
    _set_aside(repo)
    report, _ = _refresh(repo, DUE, {CODES[0]: _game("04-06-2022 - 10:00")})
    job = report[0]["job"]
    assert (job["stored"], job["unavailable"], job["errors"]) == (1, [CODES[1]], [])
    assert list(_failed(repo)) == [CODES[1]] and needs_attention(report) is False


def test_a_new_hole_on_the_day_of_the_review_still_turns_the_run_red_and_is_the_only_one_told(repo):
    _set_aside(repo)
    report, _ = _refresh(repo, DUE, calendar=[*CALENDAR, replace(CALENDAR[0], code="2265900")])
    assert needs_attention(report) is True and report[0]["freshness"]["missing_codes"] == ["2265900"]
    assert report[0]["job"]["errors"] == ["No data for match 2265900"]


def test_a_match_is_set_aside_in_the_refresh_of_its_last_failure_not_in_the_next_one(repo):
    reports = _set_aside(repo)
    assert [needs_attention(r) for r in reports] == [True] * 5 + [False]
    assert reports[-1][0]["job"]["unavailable"] == CODES


def test_a_stored_game_whose_recheck_keeps_failing_is_an_error_and_never_an_unavailable_match(repo):
    """The games of the last days are downloaded again (#646). One that cannot be is still stored: it has not failed to arrive."""
    repo[0].insert_boxscore(NAME, "1", _game(FIRST.strftime("%d-%m-%Y - %H:%M")))
    for after in SIX_REFRESHES:
        scraper = _scraper({"1": None})
        scraper.fetch_boxscore.side_effect = RuntimeError("feb down")
        job = scrape_feb_collection(_Handler(repo[0]), RefreshEntry(**ENTRY, recheck_days=3), scraper, now=FIRST + after)
        assert (job["rechecked"], job["errors"], job["unavailable"]) == (1, ["Match 1: feb down"], [])
    assert _failed(repo) == {}


def test_the_summary_does_not_count_as_new_the_matches_set_aside_regression(repo):
    """In the green refresh of 22/12/2026, 53 groups with no game stored said «nuevos guardados»: one for each match set aside."""
    _set_aside(repo)
    report, _ = _refresh(repo, DUE - timedelta(days=1))
    assert "- Partidos en FEB: 2 · nuevos guardados: 0 · ya existentes o en juego: 0 · errores: 0" in to_markdown(report)


def test_the_summary_does_not_count_as_new_a_game_that_was_corrected_regression(repo):
    played = FIRST.strftime("%d-%m-%Y - %H:%M")
    repo[0].insert_boxscore(NAME, "1", _game(played, points="70"))
    job = scrape_feb_collection(_Handler(repo[0]), RefreshEntry(**ENTRY, recheck_days=3), _scraper({"1": _game(played, points="72"), "2": _game(played)}), now=FIRST + timedelta(days=1))
    text = to_markdown([{"collection": NAME, "fatal": None, "job": job, "freshness": {"up_to_date": True, "games_in_db": 2, "last_game": None}}])
    assert "nuevos guardados: 1 ·" in text and "corregidos: 1" in text


@FAILURES
def test_the_review_of_a_fbcyl_match_that_fails_again_leaves_it_set_aside_too_regression(repo, answer):
    """FBCYL has no calendar, so its run was not red, but that day the match was told as an error and left the list of the unavailable ones."""
    scraper = MagicMock()
    scraper.get_matches.return_value = ["bad"]
    scraper.get_match_complete_data.side_effect = [answer] * 7 if answer is None else answer
    for moment in [*(FIRST + after for after in SIX_REFRESHES), DUE]:
        report = refresh_all(_Handler(repo[0]), [FBCYL], fbcyl_scraper=scraper, freshness=lambda collection: {}, now=lambda: moment)
    assert scraper.get_match_complete_data.call_count == 7
    assert (report[0]["job"]["unavailable"], report[0]["job"]["errors"]) == (["bad"], [])
    text = to_markdown(report)
    assert "nuevos guardados: 0 · ya existentes o en juego: 0 · errores: 0" in text and "se piden una vez cada 30 días): bad" in text
