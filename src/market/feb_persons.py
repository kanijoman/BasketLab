"""The persons of FEB as the identity links see them (#978): what their games and the rosters say of each ``idPlayer``. Pure functions."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set

Persons = Dict[str, Dict[str, List[str]]]


def feb_genders(catalogue: Iterable[Dict[str, Any]]) -> Dict[str, str]:
    """``{competition: F | M}`` of the FEB entries of the catalogue (the ``_competition`` of their games)."""
    return {e["competition"]: e["gender"] for e in catalogue if e.get("league", "feb") == "feb" and e.get("gender") in ("F", "M")}


def feb_persons(games: Iterable[Dict[str, Any]], rosters: Iterable[Dict[str, Any]] = (), genders: Optional[Dict[str, str]] = None) -> Persons:
    """``{feb:<idPlayer>: {names, full_names, clubs, genders, births}}``: every spelling of the name and every club (``HEADER.TEAM[].name``) of the FEB boxes, the sex of their competitions (``feb_genders``) and
    the full name and date of birth of the FEB rosters (``run_roster_sweep.py``)."""
    persons: Dict[str, Dict[str, Set[str]]] = {}

    def person(pid: str) -> Dict[str, Set[str]]:
        return persons.setdefault(pid, {"names": set(), "full_names": set(), "clubs": set(), "genders": set(), "births": set()})

    for game in games:
        gender = (genders or {}).get(str(game.get("_competition") or ""))
        clubs = {str(t.get("id")): str(t.get("name") or "").strip() for t in (game.get("HEADER") or {}).get("TEAM") or []}
        for team in (game.get("BOXSCORE") or {}).get("TEAM") or []:
            for player in team.get("PLAYER") or []:
                if player.get("id") and player.get("name"):
                    data = person(f"feb:{player['id']}")
                    data["names"].add(str(player["name"]).strip())
                    for key, value in (("clubs", clubs.get(str(team.get("id")))), ("genders", gender)):
                        if value:
                            data[key].add(value)
    for row in rosters:
        if row.get("person_id"):
            data = person(str(row["person_id"]))
            for key, value in (("full_names", row.get("name")), ("births", row.get("birth"))):
                if value:
                    data[key].add(str(value))
    return {pid: {k: sorted(v) for k, v in data.items()} for pid, data in sorted(persons.items())}
