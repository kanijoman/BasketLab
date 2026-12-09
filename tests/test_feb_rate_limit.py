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
    web_client.reset_rate_limits()
    yield fake
    web_client.reset_rate_limits()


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
        assert clock.slept == [10, 7]                      # what is left of the wait, and the second of distance the host has been given since it complained (#1291)

    def test_another_host_is_not_slowed_down(self, clock):
        client = _client((429, "10"), 200)
        client.get(FEB)
        other = WebClient()
        other.session = MagicMock()
        other.session.get.return_value = _response(200)
        other.get(OTHER)
        assert clock.slept == [10]

    def test_a_request_after_the_wait_and_the_distance_goes_out_at_once(self, clock):
        client = _client((429, "10"), 200, 200)
        client.get(FEB)
        clock.now += 5                                     # the time passes: nothing is left to wait for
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


class TestThePaceTheHostAllows:
    """#1291: after a 429 the host gets a minimum interval between requests (1 s, doubled by every 429 up to ``MAX_INTERVAL_S``) that goes away with good requests. Without a 429 nothing changes: the
    refresh of 04/12/2026 took 74 minutes because after every wait the process asked at full speed and found another 429."""

    def test_without_a_429_there_is_no_pause_at_all(self, clock):
        client = _client(200, 200, 200)
        for _ in range(3):
            client.get(FEB)
        assert clock.slept == [] and web_client.current_interval("baloncestoenvivo.feb.es") == 0

    def test_after_a_429_the_requests_are_spaced_and_the_distance_goes_down_with_the_good_ones(self, clock):
        client = _client((429, "2"), 200, 200, 200)                                    # three requests: the first needs two answers
        for _ in range(3):
            client.get(FEB)
        assert clock.slept[0] == 2 and clock.slept[1] == 1.0                              # the wait FEB asked for, then the minimum distance
        assert clock.slept[1:] == sorted(clock.slept[1:], reverse=True) and clock.slept[-1] < clock.slept[1]          # each good answer shortens it

    def test_every_429_doubles_the_distance_up_to_the_limit(self, clock):
        client = _client(429, 429, 429, 429)
        client.get(FEB)                                                                # four 429: the three of the waits and the last one
        assert web_client.current_interval("baloncestoenvivo.feb.es") == 8.0
        more = _client(429, 429, 429, 429)
        more.get(FEB)
        assert web_client.current_interval("baloncestoenvivo.feb.es") == web_client.MAX_INTERVAL_S

    def test_enough_good_requests_bring_it_back_to_no_pause(self, clock):
        client = _client((429, "1"), *([200] * 25))                                    # 25 requests: the first needs two answers
        for _ in range(25):
            client.get(FEB)
        assert web_client.current_interval("baloncestoenvivo.feb.es") == 0
        before = len(clock.slept)
        client.session.get.side_effect = [_response(200)]
        client.get(FEB)
        assert len(clock.slept) == before                                              # and the next one goes out at once

    def test_another_host_is_not_paced_by_it(self, clock):
        client = _client((429, "1"), 200)
        client.get(FEB)
        other = WebClient()
        other.session = MagicMock()
        other.session.get.return_value = _response(200)
        before = len(clock.slept)
        other.get(OTHER)
        assert len(clock.slept) == before


class TestWhatTheRefreshSaysOfIt:
    """#1291: the 74 minutes of 04/12/2026 could not be explained because the waits were not counted. Each wait is logged and the summary of the refresh says how many there were and how long they took."""

    def test_the_waits_are_counted_by_host(self, clock):
        client = _client((429, "7"), (429, "3"), 200)
        client.get(FEB)
        report = web_client.rate_limit_report()
        assert report["baloncestoenvivo.feb.es"]["waits"] == 2 and report["baloncestoenvivo.feb.es"]["waited_s"] == 10.0

    def test_each_wait_is_in_the_log(self, clock, capsys):
        _client((429, "7"), 200).get(FEB)
        assert "baloncestoenvivo.feb.es" in capsys.readouterr().out

    def test_the_summary_says_nothing_without_waits_and_says_how_many_and_how_long_with_them(self, clock):
        assert web_client.rate_limit_markdown() == ""
        _client((429, "7"), 200).get(FEB)
        text = web_client.rate_limit_markdown()
        assert "baloncestoenvivo.feb.es" in text and "1 vez" in text and "7 s" in text

    def test_the_report_of_the_refresh_carries_it(self):
        from src.services.competition_refresh import to_markdown

        text = to_markdown([], limits="## La FEB pidió frenar\n- baloncestoenvivo.feb.es: 3 veces\n")
        assert "pidió frenar" in text and "3 veces" in text


class TestReviewOf1292:
    def test_a_thread_that_slept_for_its_turn_asks_again_whether_it_is_still_allowed_to_go_out(self, clock, monkeypatch):
        """While a thread sleeps for its reserved turn another one gets a 429 that makes the host ask for more: the first must not go out in the middle of that wait."""
        host = "baloncestoenvivo.feb.es"
        state = {"calls": 0}
        original = clock.sleep

        def sleeping(seconds):
            state["calls"] += 1
            original(seconds)
            if state["calls"] == 1:
                web_client._slow_down(host, 6.0)                               # another thread was told to slow down while this one slept

        monkeypatch.setattr(web_client, "_sleep", sleeping)
        client = _client((429, "2"), 200)
        assert client.get(FEB).status_code == 200
        assert clock.slept == [2, 6.0]                                        # the wait it slept for and, after it, the longer one that appeared meanwhile

    def test_the_turns_of_the_threads_that_waited_are_spaced_again_after_a_longer_wait(self, clock):
        """After the cooldown is extended every waiting thread takes a new turn: they do not go out together at the end of it."""
        host = "baloncestoenvivo.feb.es"
        web_client._slow_down(host, 5.0)                                       # a 429: 5 s and 1 s of distance
        first = clock.now
        web_client._wait_for(host)
        web_client._slow_down(host, 20.0)                                      # another 429 meanwhile
        clock.now = first + 5
        web_client._wait_for(host)
        assert clock.now >= first + 20                                         # the cooldown that appeared is respected

    def test_the_seconds_waited_include_the_distance_between_requests(self, clock):
        client = _client((429, "2"), 200, 200)
        client.get(FEB)
        client.get(FEB)                                                        # waits 2 s for the 429 and 1 s for the distance of the next request
        report = web_client.rate_limit_report()["baloncestoenvivo.feb.es"]
        assert report["waits"] == 1 and report["waited_s"] == 3.0


class TestTheTokenOfAMatchIsAskedPoliteToo:
    """#1291: ``TokenManager`` asked the page of each match with its own session, outside the wait and the distance of the host: in the refresh of 06/12/2026 (23:31, 40 min) it logged
    «Failed to fetch token for match …: 429» on a series of matches, and a match with no token is a match with no data. It now goes through the same pacing as every other request to FEB."""

    MATCH = "https://baloncestoenvivo.feb.es/partido/2536906"

    @staticmethod
    def _page(status, retry_after=None):
        response = _response(status, retry_after)
        response.url = TestTheTokenOfAMatchIsAskedPoliteToo.MATCH
        if status == 200:
            response.headers["Authorization"] = "Bearer abc.def.ghi"
        return response

    def _manager(self, *answers):
        from src.scraper.token_manager import TokenManager

        session = MagicMock()
        session.get.side_effect = [self._page(*a) if isinstance(a, tuple) else self._page(a) for a in answers]
        return TokenManager(), session

    def test_a_429_on_the_page_of_the_match_is_asked_again_after_the_wait_and_the_token_is_found_regression(self, clock):
        manager, session = self._manager((429, "7"), 200)
        assert manager.get_token("2536906", session) == "abc.def.ghi" and clock.slept == [7]
        assert session.get.call_count == 2

    def test_the_wait_is_the_one_of_the_host_so_a_calendar_asked_next_waits_too(self, clock, monkeypatch):
        from src.scraper import schedule_client

        manager, session = self._manager((429, "7"), 200)
        manager.get_token("2536906", session)
        assert clock.slept == [7]
        schedule_client._CALENDAR_CACHE.clear()
        monkeypatch.setattr(requests, "get", lambda url, **kwargs: _response(200))
        schedule_client.http_calendar(FEB + "?y=2")
        assert clock.slept[1:] and all(seconds > 0 for seconds in clock.slept[1:])          # the calendar waited for the distance the 429 of the token left: it is the same state of the host
        assert web_client.current_interval("baloncestoenvivo.feb.es") > 0

    def test_a_429_that_does_not_go_away_gives_no_token_without_breaking_and_other_errors_are_not_asked_again(self, clock):
        manager, session = self._manager(429, 429, 429, 429)
        assert manager.get_token("2536906", session) is None and session.get.call_count == 4
        manager, session = self._manager(404)
        assert manager.get_token("2536907", session) is None and session.get.call_count == 1


class TestTheCalendarOfWebDataIsAskedPoliteToo:
    """#1291: ``Web data`` reads the calendars of FEB with 8 threads (``schedule_client.http_calendar``) with a plain ``requests.get``: a 429 was an error with no wait and the next thread asked at full speed."""

    def test_a_429_on_a_calendar_is_asked_again_after_the_wait_regression(self, clock, monkeypatch):
        from src.scraper import schedule_client

        schedule_client._CALENDAR_CACHE.clear()
        answers = iter([_response(429, "7"), _response(200)])
        calls = []
        monkeypatch.setattr(requests, "get", lambda url, **kwargs: calls.append(url) or next(answers))
        assert schedule_client.http_calendar(FEB + "?x=1") == [] and clock.slept == [7] and len(calls) == 2


class TestTheLastAnswerStillSlowsTheHostDown:
    """Review of #1310: a request that gives up after its attempts (4 x 429) did not leave the wait FEB had just asked for, so the next request of the pool could go out seconds after it."""

    def test_the_next_request_waits_what_the_last_429_asked_for(self, clock):
        first = _client(*[(429, "60")] * 4)
        assert first.get(FEB) is None and first.last_status == 429
        slept = len(clock.slept)
        _client(200).get(FEB + "?other")
        assert clock.slept[slept:] and clock.slept[slept] > 0
