"""FEB website scraper for seasons, groups, and matches."""

import re
import requests
from dataclasses import dataclass
from bs4 import BeautifulSoup
from typing import List, Dict, NamedTuple, Tuple, Optional

from utils import normalize_year, get_form_field_name, get_event_target
from .constants import (
    BASE_URL, SEASON_DROPDOWN_ID, GROUP_DROPDOWN_ID,
    HIDDEN_FIELDS, EXTENDED_TIMEOUT
)
from .web_client import FebServerError, WebClient, answered_by_the_server


class GroupPage(NamedTuple):
    """The page of a competition left showing one season and group (``FEBWebScraper.group_page``)."""

    soup: BeautifulSoup
    url: str            # the page the soup comes from (the one the postbacks go to)
    calendar_url: str   # the calendar URL of the season (the year-substituted one when it was visited): key of the Series.aspx cache
    shown: bool         # the page already showed that season and group, no postback was needed to get there


@dataclass
class _GroupNav:
    """Where ``group_page`` is while it moves the competition page to a season and a group: the page, its URL, the URL of the calendar it began with
    (the ``Series.aspx`` cache lives under its year), the hidden fields of the form and the season and group the page shows."""
    soup: BeautifulSoup
    url: str
    calendar_url: str
    hidden: Dict
    season: Optional[str]
    group: Optional[str]


class FEBWebScraper:
    """Scrapes FEB website for calendar and match information."""

    def __init__(self, web_client: WebClient):
        """
        Initialize FEB web scraper.

        Args:
            web_client: WebClient instance
        """
        self.web_client = web_client
        # Maps group_id → list of Series.aspx URLs, populated by _get_fases_groups.
        # A playoff phase (e.g. "1/2 FINAL") can have multiple brackets, each
        # represented by a separate Series.aspx?f=XXXXX page.  All matching URLs
        # are stored so _get_matches_via_series can visit every bracket.
        self._series_url_by_group: Dict[str, List[str]] = {}
        self._group_label_by_id: Dict[str, str] = {}

    def get_page_content(self, year: str) -> Tuple[BeautifulSoup, requests.Session]:
        """
        Fetch and parse webpage content for the given year.

        Args:
            year: Season year

        Returns:
            Tuple of (BeautifulSoup object, requests.Session)

        Raises:
            Exception if page fetch fails
        """
        norm_year = normalize_year(year)
        url = BASE_URL.format(year=norm_year)

        response = self.web_client.get(url, timeout=EXTENDED_TIMEOUT)
        if not response:
            raise self._failure(f"Failed to fetch page for year {year}")

        soup = BeautifulSoup(response.content, "html.parser")
        return soup, self.web_client.get_session()

    def get_seasons(self, soup: BeautifulSoup) -> List[Tuple[str, str]]:
        """
        Extract season options from the page.

        Args:
            soup: BeautifulSoup object of the page

        Returns:
            List of (season_text, season_value) tuples
        """
        season_dropdown = soup.find("select", {"id": SEASON_DROPDOWN_ID})
        if not season_dropdown:
            return []

        seasons = []
        for option in season_dropdown.find_all("option"):
            text = option.text.strip()
            if text:
                value = option.get("value", text)
                seasons.append((text, value))

        return seasons

    def get_groups(self, soup: BeautifulSoup) -> List[Tuple[str, str]]:
        """
        Extract group options from the page.

        Args:
            soup: BeautifulSoup object of the page

        Returns:
            List of (group_text, group_value) tuples
        """
        group_dropdown = soup.find("select", {"id": GROUP_DROPDOWN_ID})
        if not group_dropdown:
            return []

        groups = []
        for option in group_dropdown.find_all("option"):
            text = option.text.strip()
            if text:
                value = option.get("value", "")
                groups.append((text, value))

        return groups

    def get_groups_for_season(
        self, competition_url: str, season_value: str
    ) -> List[Tuple[str, str]]:
        """Return group options for a given season on a competition page.

        Tries the *resultados* equivalent of the URL first (which shows all
        groups including playoff phases without requiring an ASP.NET postback),
        then falls back to the classic GET + season-selection postback on the
        *calendario* page.

        The FEB website has two page families:
        - ``/calendario/`` – calendar/schedule view, sometimes only shows
          active regular-season groups in the dropdown.
        - ``/resultados/`` – results view, always lists all groups for the
          season (regular + playoff), making it the authoritative source.

        Args:
            competition_url: Full URL of the competition calendar page.
            season_value:    Season dropdown value to select before reading
                             groups (e.g. ``"2025"`` for the 2025/26 season).

        Returns:
            List of (group_label, group_value) tuples, empty on failure.
        """
        try:
            # Attempt 1: derive and fetch the resultados URL for the requested
            # season — this gives ALL groups (including playoffs) in one GET.
            results_url = self._calendar_to_results_url(competition_url, season_value)
            if results_url != competition_url:
                resp = self.web_client.get(results_url, timeout=EXTENDED_TIMEOUT)
                if resp:
                    groups = self.get_groups(BeautifulSoup(resp.content, "html.parser"))
                    if groups:
                        # Build the series URL cache so _get_matches_via_series
                        # can later reach playoff matches that are only on
                        # Series.aspx pages.  Series.aspx has no group dropdown,
                        # so we correlate by label substring matching.
                        self._build_series_cache(groups, competition_url)
                        return groups

            # Attempt 2 (fallback): GET the calendar page, POST to select the
            # season, then supplement with fasesDataList navigation links.
            # The fasesDataList on the calendar page lists playoff phases as
            # <a href="Series.aspx?f=XXXXX"> links that are outside the standard
            # group dropdown.  We GET each Series page and read the selected
            # option in the group dropdown to recover the proper group ID.
            response = self.web_client.get(competition_url, timeout=EXTENDED_TIMEOUT)
            if not response:
                return self._no_groups()
            calendar_soup = BeautifulSoup(response.content, "html.parser")
            hidden_fields = self.get_hidden_fields(calendar_soup)
            session = self.web_client.get_session()
            updated_soup, _ = self.select_season(
                session, competition_url, season_value, hidden_fields
            )
            groups = self.get_groups(updated_soup)
            existing_ids = {v for _, v in groups}
            extra = self._get_fases_groups(calendar_soup, existing_ids)
            # Also build series URL cache for any groups we know about
            if groups or extra:
                self._build_series_cache(groups + extra, competition_url)
            return groups + extra
        except FebServerError:
            raise                                                  # FEB is down: not «no groups» (the refresh defers the competition, #1146)
        except Exception:
            return self._no_groups()

    def _no_groups(self) -> List[Tuple[str, str]]:
        """No group could be read: ``[]``, unless the last request was answered with a 5xx (FEB is down), which is ``FebServerError``."""
        status = getattr(self.web_client, "last_status", None)
        if answered_by_the_server(status):
            raise FebServerError(f"FEB answered {status} listing the groups")
        return []

    def _build_series_cache(
        self, groups: List[Tuple[str, str]], calendar_url: str
    ) -> None:
        """Populate ``_series_url_by_group`` using label-substring matching.

        Series.aspx pages do not expose the group dropdown, so the group_id →
        Series URL mapping cannot be obtained by parsing those pages.  Instead,
        we match the short label of each fasesDataList link (e.g. ``"2ºA-1ºB"``)
        against the known group labels from the dropdown
        (e.g. ``"2ºA-1ºB Final"``) using case-insensitive substring containment.

        Args:
            groups:       List of ``(label, group_id)`` tuples already discovered.
            calendar_url: Competition calendar URL used to find fasesDataList.
        """
        try:
            cal_resp = self.web_client.get(calendar_url, timeout=EXTENDED_TIMEOUT)
            if not cal_resp:
                return
            soup = BeautifulSoup(cal_resp.content, "html.parser")
            for fases_label, fases_href in self._find_fases_links(soup):
                norm_fases = fases_label.upper().strip()
                if not norm_fases:
                    continue
                fed = self._groups_of_link(norm_fases, groups)
                for g_label, g_id in fed:
                    self.__dict__.setdefault("_group_label_by_id", {})[g_id] = g_label
                    if len(fed) > 1:
                        self.__dict__.setdefault("_shared_series_groups", set()).add(g_id)
                    urls = self._series_url_by_group.setdefault(g_id, [])
                    if fases_href not in urls:
                        urls.append(fases_href)
        except Exception:
            pass

    @staticmethod
    def _groups_of_link(norm_fases: str, groups: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
        """Groups a series link feeds: the one with exactly its label, else every group whose label contains it (or is contained).

        A link ``Final`` must not also feed ``1/2 Final`` (exact label wins); a link ``Play-offs`` feeds every round of the Copa
        (``Play-offs 1/16 Final``, ``Play-offs 1/8 Final``), whose matches are told apart by phase (``phase_matches``).
        """
        exact = [(l, g) for l, g in groups if l.upper().strip() == norm_fases]
        if exact:
            return exact[:1]
        return [(l, g) for l, g in groups if norm_fases in l.upper().strip() or l.upper().strip() in norm_fases]

    def _find_fases_links(self, soup: BeautifulSoup) -> List[Tuple[str, str]]:
        """Return ``(label, href)`` pairs for every Series.aspx link in fasesDataList.

        The FEB ASP.NET site renders the fasesDataList block differently depending
        on which URL format is requested:

        * **Pretty URL** (``/calendario/lf2/9/2025``): an outer ``<table>`` or
          ``<div>`` element carries an ID that ends with ``fasesDataList``.  The
          ``<a>`` links are children of that container.

        * **ASPX URL** (``calendario.aspx?g=9&t=2025&nm=lf2``): no outer
          container element; the ``<a>`` elements themselves carry IDs of the
          form ``..._fasesDataList__ctl0_seriesHyperLink`` (no parent wrapper
          with a matching ID).

        This method handles both layouts so callers don't need to care which URL
        was requested.
        """
        results: List[Tuple[str, str]] = []
        seen: set = set()

        # Layout 1: outer container whose ID ends with "fasesDataList"
        container = soup.find(id=re.compile(r"fasesDataList$"))
        if container:
            for a in container.find_all("a", href=re.compile(r"Series\.aspx", re.I)):
                href = a.get("href", "").split("#")[0]
                label = a.get_text(strip=True)
                if href and href not in seen:
                    results.append((label or href, href))
                    seen.add(href)
            return results

        # Layout 2: direct <a> elements whose ID contains "fasesDataList"
        for a in soup.find_all("a", href=re.compile(r"Series\.aspx", re.I)):
            if "fasesDataList" not in a.get("id", ""):
                continue
            href = a.get("href", "").split("#")[0]
            label = a.get_text(strip=True)
            if href and href not in seen:
                results.append((label or href, href))
                seen.add(href)
        return results

    def _get_fases_groups(
        self, soup: BeautifulSoup, existing_ids: set
    ) -> List[Tuple[str, str]]:
        """Resolve playoff groups from ``fasesDataList`` navigation links.

        The FEB calendar page shows playoff phases as ``<a>`` links inside the
        ``fasesDataList`` element when those phases are not yet included in the
        standard group dropdown (e.g. when the postback only returns regular-
        season groups).  Each link points to ``Series.aspx?f=XXXXX``.

        We GET each Series page and read the currently selected ``<option>``
        in the group dropdown to recover the proper group ID that can be used
        in form postbacks.  Only returns entries whose IDs are not already in
        ``existing_ids``.

        Args:
            soup:         Parsed HTML of the calendar page.
            existing_ids: Set of group IDs already discovered; updated in-place
                          to avoid duplicates across calls.

        Returns:
            List of (label, group_id) tuples for phases not in existing_ids.
        """
        extra: List[Tuple[str, str]] = []
        for label, href in self._find_fases_links(soup):
            resp = self.web_client.get(href, timeout=EXTENDED_TIMEOUT)
            if not resp:
                continue
            page = BeautifulSoup(resp.content, "html.parser")
            grp_sel = page.find("select", {"id": GROUP_DROPDOWN_ID})
            if not grp_sel:
                continue
            selected_opt = grp_sel.find("option", selected=True)
            if not selected_opt:
                continue
            gid = selected_opt.get("value", "")
            if gid:
                # Always cache the series URL — even when the group already
                # appears in the standard dropdown (found via /resultados/).  The
                # cache is the only reliable way to reach Series.aspx pages after
                # a group-select POST taints the ASP.NET session state.
                urls = self._series_url_by_group.setdefault(gid, [])
                if href not in urls:
                    urls.append(href)
                if gid not in existing_ids:
                    extra.append((label, gid))
                    existing_ids.add(gid)
        return extra

    @staticmethod
    def _calendar_to_results_url(calendar_url: str, season: str) -> str:
        """Derive the FEB results page URL from a calendar URL for a given season.

        FEB exposes two URL formats:
        - Pretty:  ``https://baloncestoenvivo.feb.es/calendario/lf2/9/2025``
        - Aspx:    ``https://baloncestoenvivo.feb.es/calendario.aspx?g=9&t=2025&nm=lf2``

        The corresponding results pages (which list *all* groups including
        playoff phases) follow the same pattern with ``resultados`` in place
        of ``calendario``, and the season year embedded in the URL:
        - Pretty:  ``https://baloncestoenvivo.feb.es/resultados/lf2/9/{season}``
        - Aspx:    ``https://baloncestoenvivo.feb.es/resultados.aspx?g=9&t={season}&nm=lf2``

        Returns the original URL unchanged if no substitution could be made.
        """
        if "/calendario/" in calendar_url:
            base = re.sub(r"/\d{4}$", f"/{season}", calendar_url)
            return base.replace("/calendario/", "/resultados/")
        if "calendario.aspx" in calendar_url:
            url = calendar_url.replace("calendario.aspx", "resultados.aspx")
            url = re.sub(r"([\?&]t=)\d+", rf"\g<1>{season}", url)
            return url
        return calendar_url

    def _get_matches_via_series(
        self, calendar_url: str, group_value: str, season_value: str = ""
    ) -> List[str]:
        """Fetch match codes from a Series.aspx page for a playoff group.

        Some playoff phases (e.g. "2ºA-1ºB Final") render their matches
        exclusively on a ``Series.aspx?f=XXXXX`` page.  The ``/resultados/``
        page for those groups shows the group selected in the dropdown but
        contains no match rows in the jornadaDataGrid.

        Note: Series.aspx pages have no group dropdown.  The group_id → URL
        mapping is built by label matching in ``_build_series_cache`` and
        stored in ``_series_url_by_group`` during ``get_groups_for_season``.

        Strategy:
        1. **Cache hit** — if ``_build_series_cache`` already resolved this
           group's Series URL, GET it directly (fast, no re-fetch).
        2. **Cache miss** — rebuild the cache by re-fetching groups from
           ``/resultados/`` then calling ``_build_series_cache``, and retry.

        Args:
            calendar_url:  Original competition calendar URL.
            group_value:   Group dropdown value to find matches for.
            season_value:  Season value used to derive the /resultados/ URL
                           when rebuilding the cache on a cache miss.

        Returns:
            List of match code strings, or empty list if not found.
        """
        series_hrefs = self.series_hrefs(calendar_url, group_value, season_value)
        return self._series_codes_of_group(series_hrefs, group_value) if series_hrefs else []

    def series_hrefs(self, calendar_url: str, group_value: str, season_value: str = "") -> List[str]:
        """Series.aspx URLs of a playoff group (the calendar of the group and ``get_matches`` read the same pages).

        Cache hit from ``get_groups_for_season``, else the cache is rebuilt from ``/resultados/`` + label matching
        (``season_value`` is needed for that); empty when the group has no series page.
        """
        # --- Fast path: cached Series URLs from get_groups_for_season ----------
        series_hrefs = self._series_url_by_group.get(group_value, [])
        if series_hrefs:
            return series_hrefs

        # --- Slow path: rebuild cache from /resultados/ + label matching ------
        # Used when called without a prior get_groups_for_season call (e.g. direct API usage in tests).
        if season_value:
            try:
                results_url = self._calendar_to_results_url(calendar_url, season_value)
                if results_url != calendar_url:
                    res_resp = self.web_client.get(results_url, timeout=EXTENDED_TIMEOUT)
                    if res_resp:
                        groups = self.get_groups(BeautifulSoup(res_resp.content, "html.parser"))
                        if groups:
                            self._build_series_cache(groups, calendar_url)
                            return self._series_url_by_group.get(group_value, [])
            except Exception:
                pass
        return []

    def series_pages(self, series_hrefs: List[str]):
        """``(href, soup)`` of every Series.aspx URL that answers (the others are skipped)."""
        for href in series_hrefs:
            resp = self.web_client.get(href, timeout=EXTENDED_TIMEOUT)
            if resp:
                yield href, BeautifulSoup(resp.content, "html.parser")

    def shares_series(self, group_value: str) -> bool:
        """True when the series pages of the group also feed other groups (one page for all the rounds of the Copa)."""
        return group_value in getattr(self, "_shared_series_groups", ())

    def _series_codes_of_group(self, series_hrefs: List[str], group_value: str) -> List[str]:
        label = getattr(self, "_group_label_by_id", {}).get(group_value, "")
        return self._fetch_codes_from_series_urls(series_hrefs, label, self.shares_series(group_value))

    def _series_codes(self, soup: BeautifulSoup, group_label: str, shared: bool = False) -> List[str]:
        """Match codes of a series page; when it is shared by several groups only those of the phase the group names (played ones)."""
        from .calendar_parser import parse_series, phase_matches

        if not (group_label and shared):
            return self._extract_match_codes(soup)
        return [t.code for t in phase_matches(parse_series(str(soup)), group_label, strict=True) if t.kind == "result"]

    def _fetch_codes_from_series_urls(self, series_hrefs: List[str], group_label: str = "", shared: bool = False) -> List[str]:
        """Fetch and merge match codes from multiple Series.aspx URLs.

        Visits every URL in *series_hrefs*, extracts match codes from each page,
        and returns a deduplicated list preserving encounter order.

        Args:
            series_hrefs: One or more Series.aspx URLs for a playoff phase group.

        Returns:
            Deduplicated list of match code strings.
        """
        codes: List[str] = []
        seen: set = set()
        for _, soup in self.series_pages(series_hrefs):
            for code in self._series_codes(soup, group_label, shared):
                if code not in seen:
                    codes.append(code)
                    seen.add(code)
        return codes

    def _merge_with_series_codes(
        self, codes: List[str], group_value: str, calendar_url: str, soup: BeautifulSoup
    ) -> List[str]:
        """Supplement *codes* with all codes from cached Series.aspx pages for this group.

        For playoff phases /resultados/ only shows the current jornada; the full
        series history lives on Series.aspx.  This helper populates the series URL
        cache from *soup* if it is not yet present for *group_value*, then merges
        any additional codes found on those pages (deduplicated, order preserved).

        Returns *codes* unchanged when no Series.aspx URL is available.
        """
        if not self._series_url_by_group.get(group_value):
            # Cache not yet populated for this group — try to build it from soup.
            visible_groups = self.get_groups(soup)
            if visible_groups:
                self._build_series_cache(visible_groups, calendar_url)
        series_hrefs = self._series_url_by_group.get(group_value, [])
        if not series_hrefs:
            return codes
        series_codes = self._series_codes_of_group(series_hrefs, group_value)
        seen = set(codes)
        for c in series_codes:
            if c not in seen:
                codes.append(c)
                seen.add(c)
        return codes

    @staticmethod
    def _aspx_to_pretty_calendar_url(aspx_url: str) -> str:
        """Convert ``calendario.aspx?g=G&t=T&nm=NM`` to ``/calendario/NM/G/T``.

        The FEB website exposes two URL formats for the same page.  The
        pretty-URL format (``/calendario/lf2/9/2025``) renders the
        ``fasesDataList`` playoff navigation block while the ASPX query-string
        format (``calendario.aspx?g=9&t=2025&nm=lf2``) does not.

        Returns the original URL unchanged if it is not in ASPX format or if
        the required query parameters are missing.
        """
        if "calendario.aspx" not in aspx_url:
            return aspx_url
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(aspx_url)
        qs = parse_qs(parsed.query)
        g = qs.get("g", [""])[0]
        t = qs.get("t", [""])[0]
        nm = qs.get("nm", [""])[0]
        if g and t and nm:
            base = f"{parsed.scheme}://{parsed.netloc}"
            return f"{base}/calendario/{nm}/{g}/{t}"
        return aspx_url

    def select_season(self, session: requests.Session, url: str, season_value: str,
                     hidden_fields: Dict[str, str]) -> Tuple[BeautifulSoup, Dict[str, str]]:
        """
        Perform a POST to select the season.

        Args:
            session: Requests session
            url: Target URL
            season_value: Season value to select
            hidden_fields: ASP.NET hidden form fields

        Returns:
            Tuple of (BeautifulSoup object, updated hidden_fields)

        Raises:
            Exception if POST fails
        """
        form_data = self._build_form_data(
            event_target=get_event_target(SEASON_DROPDOWN_ID),
            hidden_fields=hidden_fields,
            additional_fields={get_form_field_name(SEASON_DROPDOWN_ID): season_value}
        )

        response = self.web_client.post(url, data=form_data, timeout=EXTENDED_TIMEOUT)
        if not response:
            raise self._failure("Failed to select season")

        soup = BeautifulSoup(response.content, "html.parser")
        updated_hidden_fields = self.get_hidden_fields(soup)

        return soup, updated_hidden_fields

    def _failure(self, message: str) -> Exception:
        """The exception of a discovery request that gave no response: ``FebServerError`` when FEB answered 5xx (it is down; the refresh defers, #1146), a plain one otherwise."""
        status = getattr(self.web_client, "last_status", None)
        if answered_by_the_server(status):
            return FebServerError(f"{message} (FEB answered {status})")
        return Exception(message)

    def select_group(self, session: requests.Session, url: str, season_value: str,
                    group_value: str, hidden_fields: Dict[str, str]) -> BeautifulSoup:
        """
        Perform a POST to select the group.

        Args:
            session: Requests session
            url: Target URL
            season_value: Season value
            group_value: Group value to select
            hidden_fields: ASP.NET hidden form fields

        Returns:
            BeautifulSoup object of the response

        Raises:
            Exception if POST fails
        """
        form_data = self._build_form_data(
            event_target=get_event_target(GROUP_DROPDOWN_ID),
            hidden_fields=hidden_fields,
            additional_fields={
                get_form_field_name(SEASON_DROPDOWN_ID): season_value,
                get_form_field_name(GROUP_DROPDOWN_ID): group_value
            }
        )

        response = self.web_client.post(url, data=form_data, timeout=EXTENDED_TIMEOUT)
        if not response:
            raise self._failure("Failed to select group")

        return BeautifulSoup(response.content, "html.parser")

    def get_hidden_fields(self, soup: BeautifulSoup) -> Dict[str, str]:
        """
        Extract ASP.NET hidden fields from the page.

        Args:
            soup: BeautifulSoup object of the page

        Returns:
            Dictionary of hidden field names and values
        """
        fields = {}
        for field_name in HIDDEN_FIELDS:
            tag = soup.find("input", {"id": field_name})
            if tag and tag.has_attr("value"):
                fields[field_name] = tag["value"]
        return fields

    def get_matches(self, season_value: str, group_value: str, year: str,
                   session: requests.Session, url: Optional[str] = None) -> List[str]:
        """
        Fetch match codes for the given season and group.

        Args:
            season_value: Season value
            group_value: Group value
            year: Season year
            session: Requests session
            url: Optional URL for the competition (if not provided, uses BASE_URL)

        Returns:
            List of match codes
        """
        page = self.group_page(season_value, group_value, session, url, year)
        if page is None:
            return []
        codes = self._extract_match_codes(page.soup)
        if page.shown and codes:  # the page already showed the selection and has the matches: done
            return codes
        # Note: for playoff phases /resultados/ shows only the current jornada;
        # Series.aspx carries the full series history.  Always merge both sources.
        merged = self._merge_with_series_codes(codes, group_value, page.calendar_url, page.soup)
        if merged:
            return merged

        # Final fallback: slow-path cache rebuild for groups where Series.aspx
        # is the only source (e.g. a phase with no match rows on /resultados/).
        return self._get_matches_via_series(page.calendar_url, group_value, season_value)

    def group_page(self, season_value: str, group_value: str, session: requests.Session, url: Optional[str] = None,
                   year: Optional[str] = None, single_group_ok: bool = False) -> Optional[GroupPage]:
        """Leave the competition page showing ``season_value`` and ``group_value`` (shared by ``get_matches`` and the calendar of a group).

        A page that already shows both is returned as it is. Otherwise the season is selected through the URL of that year or a postback, a group
        that is not in the calendar dropdown (playoffs) is looked up in the results page, and the group is selected with a postback.
        ``single_group_ok``: a page without group selector counts as the group (a calendar of a single-group competition). None if the page
        cannot be read; a failing postback raises.
        """
        if url is None:        # the URL of the year of the season
            url = BASE_URL.format(year=normalize_year(year or season_value))
        response = self.web_client.get(url, timeout=EXTENDED_TIMEOUT)
        if not response:
            return None
        soup = BeautifulSoup(response.content, "html.parser")
        nav = _GroupNav(soup, url, url, {}, self._selected_value(soup, SEASON_DROPDOWN_ID), self._selected_value(soup, GROUP_DROPDOWN_ID))

        # A page that already shows both is used as it is. (Selecting the group that is ALREADY selected makes the server answer a page WITHOUT the
        # calendar: never post it.) A competition with no group selector is its own group, for a calendar.
        if (nav.season == season_value and nav.group == group_value) or (single_group_ok and soup.find("select", {"id": GROUP_DROPDOWN_ID}) is None):
            return GroupPage(soup, url, nav.calendar_url, True)

        nav.hidden = self.get_hidden_fields(soup)
        if nav.season != season_value:
            if self._go_to_seasonal_url(nav, season_value, group_value):
                return GroupPage(nav.soup, nav.url, nav.calendar_url, True)
            if nav.season != season_value:
                nav.soup, nav.hidden = self.select_season(session, nav.url, season_value, nav.hidden)
        if nav.group != group_value:
            self._look_in_results_page(nav, session, season_value, group_value)
            nav.soup = self.select_group(session, nav.url, season_value, group_value, nav.hidden)
        return GroupPage(nav.soup, nav.url, nav.calendar_url, False)

    @staticmethod
    def _selected_option(soup: BeautifulSoup, dropdown_id: str):
        """The selected ``<option>`` of a dropdown of the page, or None (no such dropdown, or nothing selected)."""
        dropdown = soup.find("select", {"id": dropdown_id})
        return dropdown and dropdown.find("option", selected=True)

    @classmethod
    def _selected_value(cls, soup: BeautifulSoup, dropdown_id: str) -> Optional[str]:
        option = cls._selected_option(soup, dropdown_id)
        return option.get("value") if option else None

    def _go_to_seasonal_url(self, nav: _GroupNav, season_value: str, group_value: str) -> bool:
        """Before an ASP.NET postback, navigate straight to the URL of that year: ``get_feb_competitions()`` gives the URLs with the CURRENT season year embedded (e.g.
        ``/lfchallenge/67/2026`` for the 2026/27 page) and a completed past season lives at ``/2025``; a GET is simpler and cannot fail as a postback does. Moves ``nav`` to
        that page and says whether it shows BOTH the season and the group (otherwise the page shows the default group, usually A)."""
        seasonal_url = self._derive_seasonal_url(nav.url, season_value)
        if seasonal_url == nav.url:
            return False
        response = self.web_client.get(seasonal_url, timeout=EXTENDED_TIMEOUT)
        if not response:
            return False
        nav.soup = BeautifulSoup(response.content, "html.parser")
        nav.url = nav.calendar_url = seasonal_url          # keep the Series.aspx cache on the right year
        nav.hidden = self.get_hidden_fields(nav.soup)
        season = self._selected_option(nav.soup, SEASON_DROPDOWN_ID)
        nav.season = season.get("value") if season else season_value
        group = self._selected_option(nav.soup, GROUP_DROPDOWN_ID)
        nav.group = group.get("value") if group else nav.group
        return nav.season == season_value and nav.group == group_value

    def _look_in_results_page(self, nav: _GroupNav, session: requests.Session, season_value: str, group_value: str) -> None:
        """A group that is not in the dropdown of the calendar (the playoff groups, found through /resultados/) would make the server answer a non-200 when posted
        (``raise_for_status`` → None → «Failed to select group»): move ``nav`` to the /resultados/ page that lists every group, with the season selected there."""
        dropdown = nav.soup.find("select", {"id": GROUP_DROPDOWN_ID})
        if dropdown and dropdown.find("option", {"value": group_value}):
            return
        results_url = self._calendar_to_results_url(nav.url, season_value)
        if results_url == nav.url:
            return
        response = self.web_client.get(results_url, timeout=EXTENDED_TIMEOUT)
        if not response:
            return
        nav.soup = BeautifulSoup(response.content, "html.parser")
        nav.hidden = self.get_hidden_fields(nav.soup)
        season = self._selected_option(nav.soup, SEASON_DROPDOWN_ID)
        if season and season.get("value") != season_value:
            nav.soup, nav.hidden = self.select_season(session, results_url, season_value, nav.hidden)
        nav.url = results_url

    @staticmethod
    def _derive_seasonal_url(url: str, season_value: str) -> str:
        """Return a URL with the year component replaced by *season_value*.

        Handles both pretty-URL format (/calendario/slug/group/YEAR) and ASPX
        query-string format (?…&t=YEAR&…).  Returns *url* unchanged when neither
        pattern is found or when the year is already correct.
        """
        if "/calendario/" in url:
            return re.sub(r"/(\d{4})$", f"/{season_value}", url)
        if "calendario.aspx" in url:
            return re.sub(r"([?&]t=)\d+", rf"\g<1>{season_value}", url)
        return url

    def _build_form_data(self, event_target: str, hidden_fields: Dict[str, str],
                        additional_fields: Dict[str, str]) -> Dict[str, str]:
        """Build ASP.NET form data for POST request."""
        form_data = {
            "__EVENTTARGET": event_target,
            "__EVENTARGUMENT": "",
            "__LASTFOCUS": ""
        }
        form_data.update(hidden_fields)
        form_data.update(additional_fields)
        return form_data

    def _extract_match_codes(self, soup: BeautifulSoup) -> List[str]:
        """
        Extract match codes from the calendar or results page.

        Supports two page structures:
        - ``/calendario/`` — match links inside ``div.tableLayout de dos columnas``
          tables, score cell has class ``resultado``.
        - ``/resultados/`` — match links inside ``table#jornadaDataGrid`` (or
          similar), no special container class; scores appear as ``"72-65"``
          directly in the ``<a>`` text.

        Only links whose text matches a completed-score pattern
        (``digits - digits``) are returned; future matches (``*-*``) are skipped.

        Args:
            soup: BeautifulSoup object of the calendar or results page

        Returns:
            List of match code strings (the ``p=`` URL parameter value)
        """
        matches: List[str] = []
        seen: set = set()

        # --- Primary: /calendario/ structure ---
        for container in soup.find_all("div", class_="tableLayout de dos columnas"):
            for table in container.find_all("table"):
                for row in table.find_all("tr")[1:]:
                    code = self._extract_match_code_from_row(row)
                    if code and code not in seen:
                        matches.append(code)
                        seen.add(code)
        if matches:
            return matches

        # --- Fallback: /resultados/ structure ---
        # Links are present anywhere on the page; filter by completed-score text.
        for link in soup.find_all("a", href=re.compile(r"[Pp]=\d+")):
            text = link.get_text(strip=True)
            if re.match(r"^\d+\s*-\s*\d+$", text):
                m = re.search(r"[Pp]=(\d+)", link["href"])
                if m and m.group(1) not in seen:
                    matches.append(m.group(1))
                    seen.add(m.group(1))
        return matches

    def _extract_match_code_from_row(self, row) -> Optional[str]:
        """
        Extract match code from a table row.

        Args:
            row: BeautifulSoup table row element

        Returns:
            Match code or None if not found
        """
        # Find result cell
        res_cell = row.find("td", class_="resultado")
        if not res_cell:
            return None

        # Find link with match parameter
        link = res_cell.find("a", href=re.compile(r"p=\d+"))
        if not link:
            return None

        # Verify it's a valid score format (e.g., "75 - 68")
        link_text = link.get_text(strip=True)
        if not re.match(r"^\d+\s*-\s*\d+$", link_text):
            return None

        # Extract match code from URL parameter
        match = re.search(r"p=(\d+)", link["href"])
        if match:
            return match.group(1)

        return None

    def get_feb_competitions(self) -> List[Dict[str, str]]:
        """
        Scrape FEB competitions page to get available competitions.

        Returns:
            List of dicts with 'name' and 'calendar_url' keys
        """
        url = "https://competiciones.feb.es/estadisticas/"
        response = self.web_client.get(url, timeout=EXTENDED_TIMEOUT)
        if not response:
            return []

        soup = BeautifulSoup(response.content, "html.parser")
        competitions = []
        seen_names = set()  # To avoid duplicates

        # Find all menu-item divs
        for menu_item in soup.find_all("div", class_="menu-item"):
            # Get competition name from menu-item-liga span
            name_span = menu_item.find("span", class_="menu-item-liga")
            if not name_span:
                continue

            comp_name = name_span.get_text(strip=True)
            if not comp_name or comp_name in seen_names:
                continue

            # Find the "Calendario" link in menu-item-links
            links_div = menu_item.find("div", class_="menu-item-links")
            if links_div:
                calendar_link = links_div.find("a", string="Calendario")
                if calendar_link and calendar_link.get("href"):
                    competitions.append({
                        "name": comp_name,
                        "results_url": calendar_link["href"]  # Keep same key name for backwards compatibility
                    })
                    seen_names.add(comp_name)

        return competitions
