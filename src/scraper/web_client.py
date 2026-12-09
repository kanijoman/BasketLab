"""Base HTTP client with retry logic."""

import re
import threading
import time
from typing import Callable, Dict, Optional
from urllib.parse import parse_qs, urlsplit

import requests

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

from .constants import DEFAULT_TIMEOUT, DEFAULT_HEADERS

# FEB links its own pages as http:// and the server answers 301 to https:// (26 of the 87 requests of a collection were that hop, #924): for the hosts known to do it the request goes
# straight to https. Any other host (a local fake server, for one) is left as it is.
HTTPS_HOSTS = frozenset({"baloncestoenvivo.feb.es", "www.fbcyl.es"})


def _feb_canonical(url: str) -> Optional[str]:
    """The address FEB redirects calendario.aspx?g=G&t=T&nm=NM, resultados.aspx?... and Series.aspx?f=ID to (301 to http://, then another 301 to https://: three requests for one
    page); None for anything that is not exactly one of those."""
    parts = urlsplit(url)
    if (parts.hostname or "").lower() != "baloncestoenvivo.feb.es":
        return None
    page, query = parts.path.lstrip("/").lower(), parse_qs(parts.query, keep_blank_values=True)
    if page in ("calendario.aspx", "resultados.aspx") and set(query) == {"g", "t", "nm"} and all(len(v) == 1 for v in query.values()):
        group, season, name = query["g"][0], query["t"][0], query["nm"][0]
        if group.isdigit() and season.isdigit() and re.fullmatch(r"[A-Za-z0-9_-]+", name):
            return f"https://baloncestoenvivo.feb.es/{page[:-5]}/{name}/{group}/{season}"
    if page == "series.aspx" and set(query) == {"f"} and len(query["f"]) == 1 and query["f"][0].isdigit():
        return f"https://baloncestoenvivo.feb.es/series/{query['f'][0]}"
    return None


def secure_scheme(url: str) -> str:
    """url over https when its host is one of HTTPS_HOSTS and it says http (the only change a POST gets: it goes where its form posts)."""
    parts = urlsplit(url)
    if parts.scheme.lower() == "http" and (parts.hostname or "").lower() in HTTPS_HOSTS:
        return "https://" + url.split("://", 1)[1]
    return url


def secure_url(url: str) -> str:
    """The address to ask for url (GET): the canonical one FEB would redirect to, or https when the host is one of HTTPS_HOSTS and it says http; otherwise as it is."""
    return _feb_canonical(url) or secure_scheme(url)


# FEB answers 429 Too Many Requests when the refresh asks too fast (#1280: 205 of them in one run of 04/12/2026, with no wait nor second attempt, and the scheduled refresh went red three days in a row).
# A 429 is asked again after a wait, and the wait is the host's: while FEB asks to slow down no request of the process goes to it (the refresh asks from several threads).
RATE_LIMIT_ATTEMPTS = 4                           # the first request and three more
RATE_WAITS_S = (5, 10, 20)                        # without a ``Retry-After`` of its own
MAX_RATE_WAIT_S = 60                              # a longer ``Retry-After`` is cut: the refresh has 70 minutes
# Besides the wait there is a distance (#1291): after a 429 the host gets a minimum interval between requests, 1 s doubled by every 429 up to ``MAX_INTERVAL_S``, and every good answer shortens it
# (``INTERVAL_DECAY``) until it goes away. Without a 429 there is none and nothing changes. The refresh of 04/12/2026 took 74 minutes because after every wait the process asked at full speed and found
# another 429: the process now finds the pace the host allows instead of knocking again. Every wait is counted (``rate_limit_report``) and logged, and the summary of the refresh says it.
FIRST_INTERVAL_S = 1.0
MAX_INTERVAL_S = 10.0
INTERVAL_DECAY = 0.8
_INTERVAL_FLOOR = 0.25                            # below it the distance is dropped
_COOLDOWNS: Dict[str, float] = {}                 # host -> when it may be asked again (``_now`` seconds)
_INTERVALS: Dict[str, float] = {}                 # host -> the minimum distance between two requests now
_NEXT_SLOT: Dict[str, float] = {}                 # host -> the earliest moment of the next request (the one after the last that went out plus the distance)
_STATS: Dict[str, Dict[str, float]] = {}          # host -> {waits, waited_s}: what the 429 cost
_COOLDOWN_LOCK = threading.Lock()


def reset_rate_limits() -> None:
    """Forget the waits, the distances and the counts (the tests; a new process starts with none)."""
    with _COOLDOWN_LOCK:
        _COOLDOWNS.clear()
        _INTERVALS.clear()
        _NEXT_SLOT.clear()
        _STATS.clear()


def current_interval(host: str) -> float:
    """The minimum distance between two requests to ``host`` now (0: none)."""
    return _INTERVALS.get(host, 0.0)


def rate_limit_report() -> Dict[str, Dict[str, float]]:
    """How many times each host asked to slow down in this process and how many seconds were waited for it."""
    with _COOLDOWN_LOCK:
        return {host: dict(stats) for host, stats in _STATS.items()}


def rate_limit_markdown() -> str:
    """The section of the summary of the refresh that says it, or nothing when no host asked to slow down."""
    report = rate_limit_report()
    if not report:
        return ""
    lines = [f"- {host}: {int(s['waits'])} {'vez' if s['waits'] == 1 else 'veces'}, {s['waited_s']:.0f} s de espera en total" for host, s in sorted(report.items())]
    return "\n".join(["## El servidor pidió frenar (429)", *lines, ""])


def _now() -> float:
    return time.monotonic()


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _retry_after(response: Optional[requests.Response], attempt: int) -> float:
    """The seconds to wait after the ``attempt``-th 429: the ``Retry-After`` of FEB when it is a number of seconds (up to ``MAX_RATE_WAIT_S``), else 5, 10, 20 (a date is not believed)."""
    raw = (response.headers.get("Retry-After") if response is not None else None) or ""
    if raw.strip().isdigit():
        return float(min(int(raw.strip()), MAX_RATE_WAIT_S))
    return float(RATE_WAITS_S[min(attempt, len(RATE_WAITS_S) - 1)])


def _wait_for(host: str) -> None:
    """Sleeps what is left of the wait FEB asked for and the distance to the last request, if some request of the process was told to slow down; the moment it takes is reserved, so the threads that
    ask together are spaced too. After sleeping the cooldown is looked at again (review of #1292): another thread may have been told to slow down meanwhile, and then this one takes a new turn
    instead of going out in the middle of that wait. The seconds slept are counted where they are slept."""
    with _COOLDOWN_LOCK:
        now = _now()
        slot = max(now, _COOLDOWNS.get(host, 0.0), _NEXT_SLOT.get(host, 0.0))
        _NEXT_SLOT[host] = slot + _INTERVALS.get(host, 0.0)
    while True:
        now = _now()
        if slot > now:
            with _COOLDOWN_LOCK:
                _STATS.setdefault(host, {"waits": 0, "waited_s": 0.0})["waited_s"] += slot - now
            _sleep(slot - now)
        with _COOLDOWN_LOCK:
            now = _now()
            if _COOLDOWNS.get(host, 0.0) <= now:
                return                                                       # nobody asked the process to wait longer while it slept: its turn stands
            slot = max(now, _COOLDOWNS[host], _NEXT_SLOT.get(host, 0.0))
            _NEXT_SLOT[host] = slot + _INTERVALS.get(host, 0.0)


def _slow_down(host: str, seconds: float, wait: bool = True) -> None:
    """The host answered 429: the distance between requests grows and, when the request is asked again (``wait``), nobody asks it for ``seconds``."""
    with _COOLDOWN_LOCK:
        _INTERVALS[host] = min(max(_INTERVALS.get(host, 0.0) * 2, FIRST_INTERVAL_S), MAX_INTERVAL_S)
        if wait:
            _COOLDOWNS[host] = max(_COOLDOWNS.get(host, 0.0), _now() + seconds)
            _STATS.setdefault(host, {"waits": 0, "waited_s": 0.0})["waits"] += 1                 # the seconds are counted where they are slept (``_wait_for``)
        interval = _INTERVALS[host]
    print(f"[WebClient] {host} asks to slow down (429): {'waiting ' + format(seconds, '.0f') + ' s, then ' if wait else ''}at least {interval:.1f} s between requests")


def _answered(host: str) -> None:
    """A good answer: the distance to the host shortens, and goes away when it is short enough."""
    with _COOLDOWN_LOCK:
        if host in _INTERVALS:
            shorter = _INTERVALS[host] * INTERVAL_DECAY
            if shorter < _INTERVAL_FLOOR:
                del _INTERVALS[host]
            else:
                _INTERVALS[host] = shorter


def paced(url: str, send: Callable[[], requests.Response]) -> requests.Response:
    """``send()`` after the wait the host asked for, again after a 429 (``RATE_LIMIT_ATTEMPTS`` in all); any other error goes up as it is (#1280). ``send`` raises ``HTTPError`` on a bad answer
    (``raise_for_status``). Every request to FEB goes through it, the token of a match too (#1291): the wait and the distance are the host's, not the request's."""
    host = (urlsplit(url).hostname or "").lower()
    for attempt in range(RATE_LIMIT_ATTEMPTS):
        _wait_for(host)
        try:
            response = send()
            _answered(host)
            return response
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code != 429:
                raise
            last = attempt == RATE_LIMIT_ATTEMPTS - 1
            _slow_down(host, _retry_after(error.response, attempt))          # also after the last one (review of #1310): this request gives up, but FEB asked the host for that wait and the next one honours it
            if last:
                raise
    raise AssertionError("unreachable")


class FebServerError(Exception):
    """FEB's server answered 5xx (it is down, not that the page changed): the refresh defers the competition instead of failing the run (#1146)."""


def _is_server_failure(exc: BaseException) -> bool:
    """A connection or timeout failure, or an HTTP 5xx answer: worth asking again. A 4xx (404: «no data») is not."""
    if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
        return True
    return isinstance(exc, requests.HTTPError) and exc.response is not None and exc.response.status_code >= 500


def answered_by_the_server(status: object) -> bool:
    """FEB's own answer, not a change of the page: a 5xx (it is down) or a 429 that did not go away (it asks us to slow down). The refresh defers the competition (#1146, #1280)."""
    return isinstance(status, int) and (status >= 500 or status == 429)


# Retry decorator for transient failures (network and server 5xx): 3 attempts with 1s/2s/4s back-off
_retry_on_connection_error = retry(
    retry=retry_if_exception(_is_server_failure),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    reraise=True,                                      # after the last attempt the request fails with its own error (the callers catch it), not with tenacity's RetryError
)


class WebClient:
    """Base HTTP client with error handling and retry logic."""

    def __init__(self, headers: Optional[Dict[str, str]] = None):
        """
        Initialize web client.

        Args:
            headers: Default headers for requests
        """
        self.headers = headers or DEFAULT_HEADERS.copy()
        self.session = requests.Session()
        self.last_status: Optional[int] = None          # the HTTP status of the last failed request (None after a good one or a failure without answer)

    def get(self, url: str, headers: Optional[Dict[str, str]] = None,
            timeout: int = DEFAULT_TIMEOUT) -> Optional[requests.Response]:
        """
        Perform GET request with error handling.

        Retries up to 3 times on ``ConnectionError`` / ``Timeout`` (1-4 s back-off).

        Args:
            url: URL to fetch
            headers: Optional headers to override defaults
            timeout: Request timeout in seconds

        Returns:
            Response object or None if failed
        """
        request_headers = self.headers.copy()
        if headers:
            request_headers.update(headers)

        try:
            response = self._execute_get(url, request_headers, timeout)
            self.last_status = None
            return response
        except requests.RequestException as e:
            self.last_status = getattr(e.response, "status_code", None)
            print(f"[WebClient] GET request failed for {url}: {e}")
            return None

    def post(self, url: str, data: Dict, headers: Optional[Dict[str, str]] = None,
             timeout: int = DEFAULT_TIMEOUT) -> Optional[requests.Response]:
        """
        Perform POST request with error handling.

        Retries up to 3 times on ``ConnectionError`` / ``Timeout`` (1-4 s back-off).

        Args:
            url: URL to post to
            data: Form data
            headers: Optional headers to override defaults
            timeout: Request timeout in seconds

        Returns:
            Response object or None if failed
        """
        request_headers = self.headers.copy()
        if headers:
            request_headers.update(headers)

        try:
            response = self._execute_post(url, data, request_headers, timeout)
            self.last_status = None
            return response
        except requests.RequestException as e:
            self.last_status = getattr(e.response, "status_code", None)
            print(f"[WebClient] POST request failed for {url}: {e}")
            return None

    def _execute_get(self, url: str, headers: Dict, timeout: int) -> requests.Response:
        """Execute a GET request; retried on ConnectionError/Timeout and, after a wait, on a 429."""
        return self._paced(url, lambda: self._send_get(url, headers, timeout))

    def _execute_post(self, url: str, data: Dict, headers: Dict, timeout: int) -> requests.Response:
        """Execute a POST request; retried on ConnectionError/Timeout and, after a wait, on a 429."""
        return self._paced(url, lambda: self._send_post(url, data, headers, timeout))

    @_retry_on_connection_error
    def _send_get(self, url: str, headers: Dict, timeout: int) -> requests.Response:
        response = self.session.get(secure_url(url), headers=headers, timeout=timeout)
        response.raise_for_status()
        return response

    @_retry_on_connection_error
    def _send_post(self, url: str, data: Dict, headers: Dict, timeout: int) -> requests.Response:
        response = self.session.post(secure_scheme(url), data=data, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response

    @staticmethod
    def _paced(url: str, send: Callable[[], requests.Response]) -> requests.Response:
        return paced(url, send)

    def get_with_retry(self, url: str, headers: Optional[Dict[str, str]] = None,
                       on_401: Optional[Callable[[], Optional[str]]] = None,
                       timeout: int = DEFAULT_TIMEOUT) -> Optional[requests.Response]:
        """
        Perform GET request with retry on 401 unauthorized.

        Args:
            url: URL to fetch
            headers: Optional headers
            on_401: Callback to refresh token on 401 error
            timeout: Request timeout in seconds

        Returns:
            Response object or None if failed
        """
        request_headers = self.headers.copy()
        if headers:
            request_headers.update(headers)

        try:
            return self._execute_get(url, request_headers, timeout)
        except requests.HTTPError as e:
            if e.response.status_code == 401 and on_401:
                print("[WebClient] Unauthorized (401), attempting to refresh token")
                new_token = on_401()
                if new_token:
                    request_headers["Authorization"] = f"Bearer {new_token}"
                    try:
                        return self._execute_get(url, request_headers, timeout)
                    except requests.RequestException as retry_e:
                        print(f"[WebClient] Retry failed: {retry_e}")
                        return None
            print(f"[WebClient] HTTP error: {e}")
            return None
        except requests.RequestException as e:
            print(f"[WebClient] Request failed: {e}")
            return None

    def get_session(self) -> requests.Session:
        """Get the underlying session object."""
        return self.session
