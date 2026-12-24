"""The persons of FEB as the identity links see them (#978): what their games and the rosters say of each ``idPlayer``. Pure functions."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from src.market.competitions import feb_competition
from src.market.link_ages import SENIOR
from src.market.person_ids import one_id

Persons = Dict[str, Dict[str, List[Any]]]
Competitions = Dict[str, Tuple[Optional[str], Optional[str]]]


def _norm(text: str) -> str:
    from src.scraper.schedule_client import normalize_name

    return normalize_name(text)


def feb_competitions(catalogue: Iterable[Dict[str, Any]]) -> Competitions:
    """``{competition: (F | M, age group | senior)}`` of the FEB entries of the catalogue, by the normalised name: ``L.F.-2`` and the ``L_F_-2`` of its collections are the same key."""
    return {_norm(e["competition"]): (e.get("gender"), e.get("age_group") if e.get("category") == "formacion" else SENIOR) for e in catalogue if e.get("league", "feb") == "feb"}


def competition_of_game(game: Dict[str, Any]) -> Tuple[str, str]:
    """``(competition, year its season starts in)`` of a game. The collection that holds it (``_collection``) says the competition as the catalogue does; the label of its page (``_competition``) is an old name
    (``LIGA EBA``) or carries the round in a third of the archive (#1406), and a postponed championship has the next season in ``_season``: they are only read without the other."""
    found = feb_competition(str(game.get("_collection") or ""))
    return (found[0].competition, found[0].season) if found else (str(game.get("_competition") or ""), str(game.get("_season") or ""))


def _played(game: Dict[str, Any], competitions: Competitions) -> Tuple[Optional[str], Optional[str], Optional[int]]:
    """``(sex, age group, year its season starts in)`` of a game."""
    label, season = competition_of_game(game)
    sex, group = competitions.get(_norm(label), (None, None))
    return sex, group, int(season) if season.isdigit() else None


def written_names(persons: Persons) -> Dict[str, str]:
    """``{feb:<idPlayer>: name}``: the longest one of the rosters or, for who is in none, of the boxes (``M. RUIZ GIL``)."""
    return {pid: max(data["full_names"] or data["names"], key=lambda name: (len(name), name)) for pid, data in persons.items() if data["full_names"] or data["names"]}


def feb_persons(games: Iterable[Dict[str, Any]], rosters: Iterable[Dict[str, Any]] = (), competitions: Optional[Competitions] = None, ids: Optional[Mapping[str, str]] = None) -> Persons:
    """``{feb:<idPlayer>: {names, full_names, clubs, genders, births, played}}``: every spelling of the name and every club (``HEADER.TEAM[].name``) of the FEB boxes, the sex of their competitions and the
    ``[age group, season]`` pairs played in them (``feb_competitions``), and the full name and date of birth of the FEB rosters (``run_roster_sweep.py``). Who has several ids (``ids``, ``links/feb.json``, #1407) is one
    person with the one that stays."""
    persons: Dict[str, Dict[str, Set[Any]]] = {}

    def person(pid: str) -> Dict[str, Set[Any]]:
        return persons.setdefault(one_id(pid, ids or {}), {"names": set(), "full_names": set(), "clubs": set(), "genders": set(), "births": set(), "played": set()})

    for game in games:
        sex, group, season = _played(game, competitions or {})
        clubs = {str(t.get("id")): str(t.get("name") or "").strip() for t in (game.get("HEADER") or {}).get("TEAM") or []}
        for team in (game.get("BOXSCORE") or {}).get("TEAM") or []:
            for player in team.get("PLAYER") or []:
                if player.get("id") and player.get("name"):
                    data = person(f"feb:{player['id']}")
                    data["names"].add(str(player["name"]).strip())
                    for key, value in (("clubs", clubs.get(str(team.get("id")))), ("genders", sex), ("played", (group, season) if group and season else None)):
                        if value:
                            data[key].add(value)
    for row in rosters:
        if row.get("person_id"):
            data = person(str(row["person_id"]))
            for key, value in (("full_names", row.get("name")), ("births", row.get("birth"))):
                if value:
                    data[key].add(str(value))
    return {pid: {**{k: sorted(v) for k, v in data.items()}, "played": [list(p) for p in sorted(data["played"])]} for pid, data in sorted(persons.items())}
