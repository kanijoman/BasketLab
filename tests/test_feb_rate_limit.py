"""FEB answers 429 Too Many Requests (#1280): the scheduled refresh of 02/12, 03/12 and 04/12/2026 went red with 205 of them in one run, because the client never waited nor asked again.

* A 429 is retried after a wait: the ``Retry-After`` of the answer (in seconds, up to ``MAX_RATE_WAIT_S``) or, without it, 5, 10 and 20 s. The wait is **shared by host**: while FEB asks to slow down, no request
  of this process goes to it (the refresh asks from several threads), instead of every one finding its own 429.
* A 429 that does not go away after the attempts is FEB's answer, not a change of the page: like a 5xx it **defers** the competition (``FebServerError``; the count of runs makes it an error if it lasts).
* A 404 is still «no data» and other hosts are not slowed down.
"""
from unittest.mock import MagicMock

import pytest
import requests
from test_competition_refresh import ENTRY, _db, _scraper  # noqa: F401  (the fixtures of the refresh tests)

from src.scraper import web_client
from src.scraper.web_client import MAX_RATE_WAIT_S, FebServerError, WebClient

FEB = "https://baloncestoenvivo.feb.es/calendario/lf2/9/2026"
OTHER = "https://www.fbcyl.es/x"


def _response(status, retry_after=None):
    response = requests.Response()
    response.status_code = status
    response._content = b"<html></html>"
    response.url = FEB
    if retry_after is not None:
        response.headers["Retry-After"] = retry_after
    return response


class Clock:
    """The clock and the sleep of the client together: a sleep moves the time, so the waits can be seen without waiting."""

    def __init__(self):
        self.now, self.slept = 1000.0, []

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture()
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(web_client, "_now", lambda: fake.now)
    monkeypatch.setattr(web_client, "_sleep", fake.sleep)
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda seconds: None)
    web_client._COOLDOWNS.clear()
    yield fake
    web_client._COOLDOWNS.clear()


def _client(*answers):
    client = WebClient()
    client.session = MagicMock()
    client.session.get.side_effect = [_response(*a) if isinstance(a, tuple) else _response(a) for a in answers]
    return client


class TestAskingAgain:
    def test_a_429_that_goes_away_is_asked_again_after_the_wait_FEB_says_regression(self, clock):
        client = _client((429, "7"), 200)
        assert client.get(FEB).status_code == 200 and clock.slept == [7] and client.last_status is None

    def test_without_retry_after_it_waits_5_then_10_then_20_seconds(self, clock):
        client = _client(429, 429, 429, 200)
        assert client.get(FEB).status_code == 200 and clock.slept == [5, 10, 20]

    def test_a_wait_longer_than_the_limit_is_cut_and_one_that_is_not_a_number_is_not_believed(self, clock):
        client = _client((429, "3600"), (429, "Wed, 21 Oct 2026 07:28:00 GMT"), 200)
        assert client.get(FEB).status_code == 200 and clock.slept == [MAX_RATE_WAIT_S, 10]

    def test_it_gives_up_after_the_attempts_and_says_it_was_a_429(self, clock):
        client = _client(429, 429, 429, 429)
        assert client.get(FEB) is None and client.last_status == 429 and len(clock.slept) == 3
        assert client.session.get.call_count == 4

    def test_a_404_is_not_asked_again_and_a_post_is_treated_the_same(self, clock):
        client = _client(404)
        assert client.get(FEB) is None and client.last_status == 404 and clock.slept == []
        post = WebClient()
        post.session = MagicMock()
        post.session.post.side_effect = [_response(429, "3"), _response(200)]
        assert post.post(FEB, {}).status_code == 200 and clock.slept == [3]


class TestTheWaitIsOfTheHost:
    def test_the_next_request_to_the_same_host_waits_what_is_left_before_going_out(self, clock):
        client = _client((429, "10"), 200, 200)
        client.get(FEB)                                    # 429, waits 10 s, 200
        clock.now -= 6                                     # the process was 6 s earlier than the end of the wait (another thread asking at the same moment)
        client.get(FEB)
        assert clock.slept == [10, 6]

    def test_another_host_is_not_slowed_down(self, clock):
        client = _client((429, "10"), 200)
        client.get(FEB)
        other = WebClient()
        other.session = MagicMock()
        other.session.get.return_value = _response(200)
        other.get(OTHER)
        assert clock.slept == [10]

    def test_a_request_after_the_wait_goes_out_at_once(self, clock):
        client = _client((429, "10"), 200, 200)
        client.get(FEB)
        client.get(FEB)
        assert clock.slept == [10]


class TestWhenItDoesNotGoAway:
    def _real_scraper(self):
        from src.scraper import FEBWebScraper

        scraper = FEBWebScraper()
        scraper.web_client.session = MagicMock()
        scraper.web_client.session.get.side_effect = lambda *a, **k: _response(429)
        scraper.web_client.session.post.side_effect = lambda *a, **k: _response(429)
        return scraper

    def test_a_429_that_stays_is_a_feb_server_error_so_the_refresh_defers_it_instead_of_failing_regression(self, clock):
        scraper = self._real_scraper().web_scraper
        with pytest.raises(FebServerError):
            scraper.get_page_content("2026")

    def test_listing_the_groups_under_a_429_is_also_a_deferral_not_an_empty_list(self, clock):
        with pytest.raises(FebServerError):
            self._real_scraper().web_scraper.get_groups_for_season(FEB, "2026")
