"""The roster of an NCAA team (#1293): the only place ESPN says where a player comes from and in which year of college she is, the two proofs the link with FEB needs (the games carry neither).

Real answer of ESPN (UConn women, season 2025/26) with the links and pictures removed.
"""
import json

import pytest
from ncaa_helpers import Clock, fixture

from src.external.ncaa_client import NcaaClient, NcaaNotFound
from src.external.ncaa_page import NcaaPageError, parse_roster


class TestReadingARoster:
    def test_a_player_has_her_id_name_year_of_college_origin_height_and_position(self):
        players = {p["id"]: p for p in parse_roster(fixture("roster_womens_41_2026"))}
        assert len(players) == 12
        assert players["5125264"] == {"id": "5125264", "name": "Jana El Alfy", "years": 3, "country": "EGY", "origin": "Cairo, Egypt", "height_cm": 196, "position": "C"}

    def test_a_player_from_the_united_states_says_so(self):
        arnold = next(p for p in parse_roster(fixture("roster_womens_41_2026")) if p["name"] == "KK Arnold")
        assert (arnold["country"], arnold["years"], arnold["origin"]) == ("USA", 4, "Germantown, WI")

    def test_what_the_answer_does_not_say_is_none_not_a_guess(self):
        data = fixture("roster_womens_41_2026")
        for key in ("experience", "birthCountry", "birthPlace", "height", "position"):
            data["athletes"][0].pop(key, None)
        first = next(p for p in parse_roster(data) if p["id"] == data["athletes"][0]["id"])
        assert (first["years"], first["country"], first["origin"], first["height_cm"], first["position"]) == (None, None, None, None, None)

    def test_a_team_without_players_is_an_empty_roster_and_a_format_that_changed_is_an_error(self):
        assert parse_roster({"athletes": []}) == []
        for bad in ({}, {"athletes": "x"}, {"athletes": [{"displayName": "No id"}]}):
            with pytest.raises(NcaaPageError):
                parse_roster(bad)


class TestAskingForARoster:
    def _client(self, urls):
        def fetch(url, agent):
            urls.append(url)
            return json.dumps(fixture("roster_womens_41_2026"))

        clock = Clock()
        return NcaaClient(fetch=fetch, sleep=clock.sleep, clock=clock.time, pause=0)

    def test_the_season_goes_as_the_year_it_ends_in_and_the_sex_in_the_path(self):
        urls = []
        assert len(self._client(urls).roster("F", "41", 2025)) == 12
        assert urls == ["https://site.api.espn.com/apis/site/v2/sports/basketball/womens-college-basketball/teams/41/roster?season=2026"]

    def test_a_team_that_does_not_exist_is_not_found(self):
        import urllib.error

        def fetch(url, agent):
            raise urllib.error.HTTPError(url, 404, "nf", {}, None)

        with pytest.raises(NcaaNotFound):
            NcaaClient(fetch=fetch, sleep=lambda s: None, pause=0).roster("M", "9", 2025)
