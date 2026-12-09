"""The sweep of the NCAA rosters (#1293): the year of college, the birth country and the height of every Division I player, which the games do not carry and the link with FEB needs.

One request per team and season to ``teams/<id>/roster`` of ESPN, kept in ``ncaa-rosters/<season>.json`` of the private ``basketlab-archive-ext`` with the machinery of the FEB sweep (``roster_run.plan_sweep``,
``roster_store``): the current season (the latest asked for) is swept whole on every run, the closed ones once and newest first, at most ``budget`` teams of them per run; the rows of a swept team replace
the old ones (a player who left disappears), the swept teams add up between runs and a run with no news changes no byte. The teams of a season are the ones of its standings, for each sex: ESPN uses one
id for both (41 is UConn men and women), so the team of a row is ``<sex>:<id>``.

What does not answer is not marked as swept and is asked for again; a team with no page (404) is swept with no rows, not asked for ever; a spent budget of requests (``NcaaBudgetExhausted``) saves what
answered and says the run is not ``complete``.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.external.ncaa_client import NcaaBudgetExhausted, NcaaFetchError, NcaaNotFound
from src.market.canonical import source_id
from src.market.roster_run import plan_sweep
from src.market.roster_store import merge_season, read_swept

SEXES = ("M", "F")


def _teams(client: Any, seasons: Iterable[int]) -> Tuple[Dict[str, List[str]], bool]:
    """``({season: ["<sex>:<id>"]}, complete)`` from the standings: a season whose standings cannot be read is left for the next run."""
    teams: Dict[str, List[str]] = {}
    complete = True
    for year in sorted({int(s) for s in seasons}):
        for sex in SEXES:
            try:
                ids = list(client.standings(sex, year))
            except NcaaNotFound:
                continue
            except (NcaaFetchError, OSError):
                complete = False
                continue
            if ids:
                teams.setdefault(str(year), []).extend(f"{sex}:{i}" for i in ids)
    return teams, complete


def _rows(season: str, team: str, players: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sex = team.split(":")[0]
    return [{**{k: v for k, v in p.items() if k != "id"}, "person_id": source_id("ncaa", p["id"]), "team_id": team, "season": season, "sex": sex} for p in players]


def sweep_ncaa_rosters(client: Any, folder: Any, seasons: Iterable[int], budget: Optional[int] = None) -> Dict[str, Any]:
    """Run the sweep and merge what ESPN answered into ``folder``. Returns ``{planned, swept, left, missing, changed, complete}`` as the FEB one does, ``complete`` false when a standings or the
    budget of requests of the client stopped it short."""
    folder = Path(folder)
    teams, complete = _teams(client, seasons)
    before = read_swept(folder)
    full, plan = plan_sweep(teams, before), plan_sweep(teams, before, None, budget)
    rows: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    answered: Dict[str, List[str]] = defaultdict(list)
    missing: List[Tuple[str, str]] = []
    for season, team in plan:
        sex, team_id = team.split(":")
        try:
            players = client.roster(sex, team_id, int(season))
        except NcaaBudgetExhausted:
            complete = False
            break
        except NcaaNotFound:
            players = []
        except (NcaaFetchError, OSError):
            missing.append((season, team))
            continue
        rows[season].extend(_rows(season, team, players))
        answered[season].append(team)
    changed = [season for season in sorted(answered, reverse=True) if merge_season(folder, season, rows[season], swept=answered[season])]
    swept = sum(len(v) for v in answered.values())
    return {"planned": len(plan), "swept": swept, "left": len(full) - len(plan), "missing": sorted(missing), "changed": changed, "complete": complete and not missing}
