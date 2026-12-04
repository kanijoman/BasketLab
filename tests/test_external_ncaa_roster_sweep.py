"""The sweep of the NCAA rosters (#1293): one request per team and season to ``teams/<id>/roster``, kept in ``ncaa-rosters/<season>.json`` of the external archive with the machinery of the FEB sweep
(``roster_store``: the rows of a swept team replace the old ones, the swept teams add up between runs, no timestamp). A team id is the same for both sexes in ESPN (41 is UConn men and women), so
the team of a row is ``<sex>:<id>``.
"""
import urllib.error
from pathlib import Path

from ncaa_helpers import fixture

from src.external.ncaa_client import NcaaBudgetExhausted, NcaaFetchError, NcaaNotFound
from src.external.ncaa_page import parse_roster
from src.external.ncaa_roster_sweep import sweep_ncaa_rosters
from src.market.roster_store import read_rosters, read_swept

ROSTER = parse_roster(fixture("roster_womens_41_2026"))


class FakeClient:
    """The client of ESPN with the standings and the rosters it was told about; ``broken`` maps ``(sex, team)`` to the exception its roster raises."""

    def __init__(self, teams, broken=None, budget=None):
        self.teams, self.broken, self.budget, self.asked = teams, broken or {}, budget, []

    def standings(self, sex, year):
        return {t: {"name": f"Team {t}", "conference_id": "1", "conference": "C"} for t in self.teams.get((sex, year), [])}

    def roster(self, sex, team, year):
        if self.budget is not None and len(self.asked) >= self.budget:
            raise NcaaBudgetExhausted("spent")
        self.asked.append((sex, team, year))
        if (sex, team) in self.broken:
            raise self.broken[(sex, team)]
        return [dict(p, id=f"{team}{p['id']}") for p in ROSTER[:2]]


def sweep(tmp_path, client, seasons=(2025,), budget=None):
    return sweep_ncaa_rosters(client, tmp_path / "ncaa-rosters", list(seasons), budget=budget)


class TestSweepingTheRosters:
    def test_a_row_per_player_with_the_team_of_its_sex_and_the_season(self, tmp_path):
        summary = sweep(tmp_path, FakeClient({("F", 2025): ["41"], ("M", 2025): ["41"]}))
        rows = read_rosters(tmp_path / "ncaa-rosters")
        assert summary["swept"] == 2 and summary["planned"] == 2 and len(rows) == 4
        assert {r["team_id"] for r in rows} == {"F:41", "M:41"} and {r["season"] for r in rows} == {"2025"}
        first = next(r for r in rows if r["team_id"] == "F:41")
        assert first["person_id"].startswith("ncaa:") and {"name", "years", "country", "origin", "height_cm", "position", "sex"} <= set(first)

    def test_a_second_run_with_nothing_new_changes_no_byte_and_asks_nothing_of_a_closed_season(self, tmp_path):
        client = FakeClient({("F", 2025): ["41"], ("F", 2024): ["41"]})
        sweep(tmp_path, client, seasons=(2025, 2024))
        before = {p.name: p.read_bytes() for p in (tmp_path / "ncaa-rosters").glob("*.json")}
        again = FakeClient({("F", 2025): ["41"], ("F", 2024): ["41"]})
        summary = sweep(tmp_path, again, seasons=(2025, 2024))
        assert summary["changed"] == [] and again.asked == [("F", "41", 2025)]                # the current season is asked every time, the closed one once
        assert {p.name: p.read_bytes() for p in (tmp_path / "ncaa-rosters").glob("*.json")} == before

    def test_a_player_who_left_a_roster_disappears_with_the_next_sweep_of_it(self, tmp_path):
        sweep(tmp_path, FakeClient({("F", 2025): ["41"]}))

        class Smaller(FakeClient):
            def roster(self, sex, team, year):
                return [dict(ROSTER[0], id=f"{team}{ROSTER[0]['id']}")]

        sweep(tmp_path, Smaller({("F", 2025): ["41"]}))
        assert len(read_rosters(tmp_path / "ncaa-rosters")) == 1


class TestWhenSomethingGoesWrong:
    def test_the_budget_cuts_the_closed_seasons_and_the_next_run_goes_on(self, tmp_path):
        teams = {("F", 2025): ["1"], ("F", 2024): ["1", "2", "3"]}
        first = sweep(tmp_path, FakeClient(teams), seasons=(2025, 2024), budget=2)
        assert (first["planned"], first["left"]) == (3, 1)
        second = sweep(tmp_path, FakeClient(teams), seasons=(2025, 2024), budget=2)
        assert second["left"] == 0 and read_swept(tmp_path / "ncaa-rosters")["2024"] == {"F:1", "F:2", "F:3"}

    def test_a_team_ESPN_cannot_answer_is_asked_again_next_time_and_the_others_are_kept(self, tmp_path):
        client = FakeClient({("F", 2025): ["1", "2"]}, broken={("F", "1"): NcaaFetchError("HTTP 500")})
        summary = sweep(tmp_path, client)
        assert summary["missing"] == [("2025", "F:1")] and read_swept(tmp_path / "ncaa-rosters")["2025"] == {"F:2"}

    def test_a_team_without_a_page_is_swept_with_no_rows_not_asked_forever(self, tmp_path):
        client = FakeClient({("F", 2024): ["1"], ("F", 2025): []}, broken={("F", "1"): NcaaNotFound("404")})
        sweep(tmp_path, client, seasons=(2025, 2024))
        assert read_swept(tmp_path / "ncaa-rosters")["2024"] == {"F:1"}

    def test_when_the_budget_of_requests_is_spent_what_answered_is_saved_and_the_rest_is_left(self, tmp_path):
        client = FakeClient({("F", 2025): ["1", "2", "3"]}, budget=1)
        summary = sweep(tmp_path, client)
        assert read_swept(tmp_path / "ncaa-rosters")["2025"] == {"F:1"} and summary["swept"] == 1 and summary["complete"] is False

    def test_a_season_whose_standings_ESPN_does_not_give_is_a_missing_season_not_a_crash(self, tmp_path):
        class NoStandings(FakeClient):
            def standings(self, sex, year):
                raise urllib.error.URLError("down")

        summary = sweep(tmp_path, NoStandings({}))
        assert summary["swept"] == 0 and summary["planned"] == 0 and summary["complete"] is False
