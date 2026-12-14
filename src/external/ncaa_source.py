"""The NCAA source (#888, D4 of epic #872): what the daily refresh of the external sources registers for ``ncaa``.

For each entry of the catalogue (a conference, a season and a sex) it reads the scoreboards of the days of the season, keeps the FINISHED games that belong to its conference the archive does not have
yet and asks for each one, handing over the canonical document (``ncaa_canonical``).

* **Which conference owns a game** (decided on 23/11/2026): a game between two conferences is ASKED FOR once, by the HOME team's conference; when the home team is not Division I, by the visitor's; a game
  with no Division I team belongs to nobody. Since #1354 the owner's copy is also kept, with no request, by the competition of the other conference (``ncaa_share``, ``share``). The game is kept complete: its teams, the box of both and every play, with the conference each team played in that day.
* **The days**: the first time the whole season (from 25 October to 20 April, never beyond today); later ones from the date the refresh gives (the last good run minus the rewrite window). The scoreboard of
  a day is read ONCE per run for every conference of the same sex.
* **A budget of requests per run** (the client's): the first load of a season is thousands of games, so it goes by batches. When it is spent the source stops, keeps what it had and says it is NOT
  ``complete``: the refresh does not move the date the next run starts from, so no day is skipped; what is already stored is in ``known`` and is not asked for again.
* **The calendar** (#1101): ``schedule`` keeps the scoreboards of the regular season for the calendars of the conferences (``ncaa_calendar``): every day once, the last 3 and the next 7 on every run
  (results and changes of the last days), the later ones once a week; within the same budget, after the games (a day already read by ``fetch`` is not asked again).
* **A game that cannot be had is skipped and said** (``notes``), never a reason to stop the rest. A site that changed its FORMAT is different: if NONE of the games of the WHOLE RUN could be read (``finish()``, #1086: not per entry) the run fails
  (``NcaaPageError`` naming a game), so that the issue opens instead of a quiet empty archive. A scoreboard that cannot be read stops the run (``NcaaFetchError``): it is not an empty day.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import AbstractSet, Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_client import NcaaBudgetExhausted, NcaaClient, NcaaFetchError, NcaaNotFound
from src.external.ncaa_page import NcaaPageError
from src.external.ncaa_share import share_between_conferences
from src.market.canonical import source_id

DEFAULT_BUDGET = 1200                          # requests per run: ~20 minutes at one request a second
SEASON_FIRST_DAY = (10, 25)                    # the exhibitions and the first games of the season
SEASON_LAST_DAY = (4, 20)                      # after the Final Four of both sexes
SCHEDULE_PAST, SCHEDULE_NEXT, SCHEDULE_WEEKLY = 3, 7, 7  # the calendar: the days asked again on every run (before and after today) and how often the later ones are


class NcaaSource:
    name = "ncaa"
    light_history = True                         # #967: play-by-play and shots only of the current season and the previous one (the older ones keep the box)
    # #1195: the NCAA men games stored before #1131 have no ``HEADER.PERIODS`` (they are still counted as four quarters of 10 and their play-by-play was built with them): they are asked for again
    refetch_filter = {"HEADER.PERIODS": {"$exists": False}, "HEADER.competition": {"$regex": "(^| )Men$"}}

    def __init__(self, client: NcaaClient, today: Optional[Callable[[], date]] = None) -> None:
        self.client, self.today = client, today or date.today
        self.notes: List[str] = []
        self.complete = True
        self.read = 0                                  # games read in the whole run
        self.failed_format: Optional[str] = None       # the last game whose summary was not in the expected format (``id: error``)
        self._boards: Dict[Tuple[str, date], List[Dict[str, Any]]] = {}
        self._names: Dict[Tuple[str, int], Dict[str, str]] = {}

    @staticmethod
    def owner(game: Dict[str, Any]) -> Optional[str]:
        """The conference whose competition keeps the game: the one of the home team, or the visitor's when the home team is not Division I; ``None`` when neither is."""
        by_side = sorted(game["teams"], key=lambda t: not t["home"])          # the home team first
        return next((t["conference_id"] for t in by_side if t["conference_id"]), None)

    @staticmethod
    def share(db: Any, collections: Dict[str, Dict[str, Any]]) -> int:
        """After the games of every entry: a game between two conferences is also kept by the competition of the other one (#1354), copied from the owner's with no request."""
        return share_between_conferences(db, collections)

    def _stop(self, error: Exception) -> None:
        if self.complete:                       # once per run: the entries after the first one only repeat it (#1073)
            self.notes.append(f"budget: {error}")
        self.complete = False

    def _board(self, sex: str, day: date) -> List[Dict[str, Any]]:
        if (sex, day) not in self._boards:
            self._boards[(sex, day)] = self.client.scoreboard(sex, day.isoformat())
        return self._boards[(sex, day)]

    def _conference_names(self, sex: str, season: int) -> Dict[str, str]:
        if (sex, season) not in self._names:
            try:
                self._names[(sex, season)] = {c["id"]: c["name"] for c in self.client.conferences(sex, season)}
            except NcaaBudgetExhausted:
                raise
            except NcaaFetchError as error:
                self.notes.append(f"conferences {sex} {season}: {error}")
                self._names[(sex, season)] = {}
        return self._names[(sex, season)]

    def fetch(self, entry: Dict[str, Any], since: Optional[str], known: AbstractSet[str]) -> Iterator[Dict[str, Any]]:
        sex, season, conference = entry["gender"], int(entry["season_value"]), entry["ncaa"]["conference_id"]
        try:
            names = self._conference_names(sex, season)
        except NcaaBudgetExhausted as error:
            self._stop(error)
            return
        day = date(season, *SEASON_FIRST_DAY)
        if since:
            day = max(day, date.fromisoformat(since))
        last = min(date(season + 1, *SEASON_LAST_DAY), self.today())
        while day <= last:
            try:
                board = self._board(sex, day)
            except NcaaBudgetExhausted as error:
                self._stop(error)
                return
            for listed in board:
                if not listed["finished"] or self.owner(listed) != conference or source_id("ncaa", listed["game_id"]) in known:
                    continue
                try:
                    game = self.client.game(sex, listed["game_id"])
                except NcaaBudgetExhausted as error:
                    self._stop(error)
                    return
                except NcaaNotFound:
                    self.notes.append(f"{listed['game_id']}: not found")
                    continue
                except NcaaFetchError as error:
                    self.notes.append(f"{listed['game_id']}: {error}")
                    continue
                except NcaaPageError as error:
                    self.failed_format = f"{listed['game_id']}: {error}"
                    self.notes.append(f"{listed['game_id']}: format: {error}")
                    continue
                self.read += 1
                yield to_canonical(game, entry, names)
            day += timedelta(days=1)

    @staticmethod
    def _due(day: date, read: Optional[Dict[str, Any]], today: date) -> bool:
        if read is None:
            return True
        if today - timedelta(days=SCHEDULE_PAST) <= day <= today + timedelta(days=SCHEDULE_NEXT):
            return True
        return day > today and date.fromisoformat(read["asked"]) <= today - timedelta(days=SCHEDULE_WEEKLY)

    def schedule(self, previous: Optional[Dict[str, Any]], season: int, sexes: Iterable[str]) -> Dict[str, Any]:
        """The scoreboards of the regular season of ``season`` for ``sexes`` (``{"season", "days": {sex: {day: {"asked", "games"}}}}``), refreshing ``previous`` (one of another season starts again).
        A spent budget or a scoreboard that cannot be read stops it with what it had (noted)."""
        from src.external.ncaa_calendar import REGULAR_LAST_DAY, league_games

        today, sexes = self.today(), list(sexes)
        kept = (previous or {}).get("days", {}) if (previous or {}).get("season") == season else {}
        out: Dict[str, Any] = {"season": season, "days": {sex: dict(kept.get(sex, {})) for sex in sexes}}
        for sex in sexes:
            day = date(season, *SEASON_FIRST_DAY)
            while day <= date(season + 1, *REGULAR_LAST_DAY):
                if self._due(day, out["days"][sex].get(day.isoformat()), today):
                    try:
                        out["days"][sex][day.isoformat()] = {"asked": today.isoformat(), "games": league_games(self._board(sex, day))}
                    except NcaaBudgetExhausted as error:
                        self._stop(error)
                        return out
                    except NcaaFetchError as error:
                        self.notes.append(f"schedule {sex} {day}: {error}")
                        return out
                day += timedelta(days=1)
        return out

    def finish(self) -> None:
        """The end of the run (#1086): if games were asked for and NONE of the whole run could be read because of their format, the site changed and the run fails (a quiet empty archive would hide it); a malformed
        game among readable ones is only noted, and it must not stop the entries after it (it used to raise at the end of each entry's loop)."""
        if self.failed_format and not self.read:
            raise NcaaPageError(self.failed_format)
