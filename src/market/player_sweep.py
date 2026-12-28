"""The sweep of the players' pages (#1412): who FEB says are the ones that are on no roster.

``roster_run`` reads the rosters, which only list who is still in the team. Here each id of the boxes that is on none of them is asked for ONCE (``player_page``): his name and his birth do not change. The page is the one
of the player in a team and may be blank in one he left, so his teams are tried, the newest first, until one names him. The newest season goes first and a ``budget`` of players per run cuts the first load, about 4,000; then
only the new ids are left. A 404 and a blank page are kept for ever, so none is believed unless the page of somebody who is on a roster can be read before and after: if FEB moved its pages or had none for a while, the
whole backlog would be given up in silence. ``BREAK_AFTER`` failures in a row stop the run. What was read is saved, and who did not answer is asked for again on the next one.
"""
from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Callable, DefaultDict, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from src.local_data.images_source import BREAK_AFTER
from src.market.identity import PREFIX
from src.market.player_page import BLANK, GONE, fetch_player
from src.market.roster_run import feb_ids_by_season
from src.market.roster_store import PlayerPages, merge_players, read_players
from src.market.roster_sweep import DELAY_S

Squads = List[Tuple[str, str]]               # the (season, team id) of a player, the newest first
Ask = Callable[[str, str], Any]              # what the page of a (team id, person id) answers
_ROSTER_PAGES = 3                            # of the last roster, tried until one is read: a page may be missing


def squads_of_players(connection: Any, names: Iterable[str], catalogue: Iterable[Mapping[str, Any]]) -> Dict[str, Squads]:
    """``{person id: [(season, team id)]}`` of everybody in the FEB games of ``names``, the newest first."""
    pipeline = [{"$unwind": "$BOXSCORE.TEAM"}, {"$unwind": "$BOXSCORE.TEAM.PLAYER"}, {"$group": {"_id": {"team": "$BOXSCORE.TEAM.id", "player": "$BOXSCORE.TEAM.PLAYER.id"}}}]
    squads: DefaultDict[str, Set[Tuple[str, str]]] = defaultdict(set)
    for season, found in feb_ids_by_season(connection, names, catalogue, pipeline):
        if found.get("team") and found.get("player"):
            squads[f"{PREFIX}{found['player']}"].add((season, str(found["team"])))
    return {pid: sorted(places, reverse=True) for pid, places in squads.items()}


def plan_players(squads: Mapping[str, Squads], known: Iterable[str], blank: Iterable[Tuple[str, str]] = (), budget: Optional[int] = None) -> List[Tuple[str, Squads]]:
    """``[(person id, the squads to ask with)]``: who is not ``known`` (on a roster, or answered already), without the teams where he was ``blank``; the newest season first, at most ``budget`` players."""
    known, blank = set(known), set(blank)
    left = [(pid, [(season, team) for season, team in squads[pid] if (pid, team) not in blank]) for pid in sorted(squads) if pid not in known]
    plan = sorted((ask for ask in left if ask[1]), key=lambda ask: ask[1][0][0], reverse=True)
    return plan if budget is None else plan[:max(budget, 0)]


def _asker(get: Optional[Callable[..., Any]], sleep: Callable[[float], None], delay: float) -> Ask:
    """The pages of FEB, one request at a time with a pause between them."""
    asked = 0

    def ask(team: str, pid: str) -> Any:
        nonlocal asked
        if asked:
            sleep(delay)
        asked += 1
        return fetch_player(team, pid.removeprefix(PREFIX), get=get)
    return ask


def _feb_answers(rosters: Iterable[Mapping[str, Any]], ask: Ask) -> bool:
    """Whether FEB can be believed when it says that a player has no page: the one of somebody of the last roster is read."""
    latest = sorted(rosters, key=lambda r: (str(r["season"]), str(r["person_id"])), reverse=True)[:_ROSTER_PAGES]
    return any(isinstance(ask(str(r["team_id"]), str(r["person_id"])), dict) for r in latest)


def _answer(pid: str, squads: Squads, ask: Ask) -> Tuple[str, Any, Set[Tuple[str, str]]]:
    """``(season, answer, blank)``: what the first of his teams where his page is not blank says, and the ``(person id, team id)`` of the ones where it was."""
    blank: Set[Tuple[str, str]] = set()
    for season, team in squads:
        answer = ask(team, pid)
        if answer != BLANK:
            return season, answer, blank
        blank.add((pid, team))
    return squads[0][0], BLANK, blank


def _read_pages(plan: List[Tuple[str, Squads]], ask: Ask) -> Tuple[Dict[str, PlayerPages], bool]:
    """``({season: what it answered}, whether it was stopped)``: it goes on until ``BREAK_AFTER`` players in a row have no answer."""
    found: DefaultDict[str, PlayerPages] = defaultdict(lambda: PlayerPages([], set(), set()))
    failures = 0
    for pid, squads in plan:
        season, answer, blank = _answer(pid, squads, ask)
        failures = failures + 1 if answer is None else 0
        if answer == GONE:
            found[season].gone.add(pid)
        elif answer in (None, BLANK):
            if blank:                                    # also when the next team did not answer: he is asked for again only with the ones that are left
                found[season].blank.update(blank)
        else:
            found[season].rows.append({"person_id": pid, "season": season, **answer})
        if failures == BREAK_AFTER:
            return found, True
    return found, False


def sweep_players(folder: Any, squads: Mapping[str, Squads], rosters: Iterable[Mapping[str, Any]], get: Optional[Callable[..., Any]] = None, sleep: Callable[[float], None] = time.sleep,
                  delay: float = DELAY_S, budget: Optional[int] = None) -> Dict[str, Any]:
    """Ask FEB for the pages of who is on no roster and add them to ``folder`` (``players/``). ``squads`` is ``squads_of_players`` and ``rosters`` the rows of ``rosters/``. Returns ``{planned, read, gone, blank, missing,
    left, stopped, changed}``: how many players were to be asked for, had a page, were retired or had nothing in it, who did not answer, how many the budget left for the next run, whether FEB stopped answering and the
    seasons whose file changed."""
    rosters, old = list(rosters), read_players(folder)
    known = {str(r["person_id"]) for r in [*rosters, *old.rows]} | old.gone
    plan, ask = plan_players(squads, known, old.blank, budget), _asker(get, sleep, delay)
    found, stopped = _read_pages(plan, ask) if plan and _feb_answers(rosters, ask) else ({}, bool(plan))
    if any(pages.gone or pages.blank for pages in found.values()) and not _feb_answers(rosters, ask):
        found, stopped = {season: PlayerPages(pages.rows, set(), set()) for season, pages in found.items() if pages.rows}, True
    changed = [season for season in sorted(found, reverse=True) if merge_players(folder, season, found[season])]
    read = {row["person_id"] for pages in found.values() for row in pages.rows}
    gone = {pid for pages in found.values() for pid in pages.gone}
    said_nothing = {pair for pages in found.values() for pair in pages.blank}
    blank = {pid for pid, places in plan if all((pid, team) in said_nothing for _, team in places)}
    return {"planned": len(plan), "read": len(read), "gone": len(gone), "blank": len(blank), "missing": [pid for pid, _ in plan if pid not in read | gone | blank],
            "left": len(plan_players(squads, known, old.blank)) - len(plan), "stopped": stopped, "changed": changed}
