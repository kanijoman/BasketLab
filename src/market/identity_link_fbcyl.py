"""The link of the players of FBCYL to the person of FEB (#978).

FBCYL has no date of birth: the name key finds the candidates, the sex, the category of the player and the given name, when both sides write it, discard those that cannot be her, and the club or the full name with a birth that fits corroborates the
only one left. Measured on the whole archive (docs/evaluaciones/2026-11-18_enlace-fiba-feb.md). Pure functions, no I/O.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from src.market.feb_persons import Persons
from src.market.link_ages import SENIOR, age_fits
from src.market.link_clubs import club_match
from src.market.link_names import another_given_name, full_name, name_key, surname_pairs

CLUB_METHOD, BIRTH_METHOD, REVIEW_METHOD, UNIQUE_METHOD = "name+club", "name+birth", "name", "name+unique"
_MAX_CANDIDATES = 5


def fbcyl_age_groups(catalogue: Iterable[Dict[str, Any]]) -> Dict[str, str]:
    """``{competition_id: U16 | U18 | senior}`` of the FBCYL entries of the catalogue: the age group of a ``formacion`` one and ``senior`` for the rest (Primera Nacional has no category)."""
    out = {}
    for entry in catalogue:
        fbcyl = entry.get("fbcyl") if entry.get("league") == "fbcyl" else None
        if isinstance(fbcyl, dict) and fbcyl.get("competition_id"):
            group = entry.get("age_group") if entry.get("category") == "formacion" else SENIOR
            if group:
                out[str(fbcyl["competition_id"])] = group
    return out


def _unwrapped(value: Any) -> Any:
    return next(iter(value.values())) if isinstance(value, dict) and value else value


def _season(value: Any) -> Optional[int]:
    text = str(_unwrapped(value) or "")
    return int(text) if text.isdigit() else None


def fbcyl_players(docs: Iterable[Dict[str, Any]], age_groups: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """The persons of FBCYL games (``stats.teams[].players[]``), one per ``uuid`` (the ``actorId`` changes in every game), sorted by id: ``{id: fbcyl:<uuid>, uuid, name, names, clubs, genders, age_groups,
    seasons, periods}`` over every game (``periods``: the real ``[age group, season]`` pairs) (``age_groups``: ``fbcyl_age_groups`` of the catalogue). A player without ``uuid`` is left out."""
    found: Dict[str, Dict[str, Set[Any]]] = {}
    for doc in docs:
        group, season, gender = (age_groups or {}).get(str(_unwrapped(doc.get("_competition")))), _season(doc.get("_season")), doc.get("_gender")
        for team in ((doc.get("stats") or {}).get("teams")) or []:
            for player in team.get("players") or []:
                if not player.get("uuid") or not player.get("name"):
                    continue
                person = found.setdefault(str(player["uuid"]), {"names": set(), "clubs": set(), "genders": set(), "age_groups": set(), "seasons": set()})
                person.setdefault("periods", set())
                person["names"].add(" ".join(str(player["name"]).split()))
                for key, value in (("clubs", str(team.get("name") or "").strip()), ("genders", gender if gender in ("F", "M") else None), ("age_groups", group), ("seasons", season)):
                    if value:
                        person[key].add(value)
                if group and season:
                    person["periods"].add((group, season))
    return [{"id": f"fbcyl:{uuid}", "uuid": uuid, "name": sorted(p["names"])[0], **{k: sorted(v) for k, v in p.items() if k != "periods"}, "periods": [list(x) for x in sorted(p["periods"])]} for uuid, p in sorted(found.items())]


def _names(player: Dict[str, Any]) -> List[str]:
    return player.get("names") or [player.get("name")]


def _could_be(player: Dict[str, Any], person: Dict[str, List[str]]) -> bool:
    """The same sex (when both are known), a birth, or without it the categories she played in FEB, that does not rule out the category of the player (#1406), and no other given name (#1404)."""
    mine, theirs = set(player.get("genders", [])), set(person.get("genders", []))
    same_sex = not mine or not theirs or bool(mine & theirs)
    return same_sex and age_fits(player, person) is not False and not another_given_name(_names(player), [*person["names"], *person["full_names"]])


def _index(persons: Persons) -> Dict[str, Any]:
    """The persons by name key, by the last two surnames (for a compound given name), by full name, and the full names FEB gives to persons with different dates of birth (homonyms: no evidence)."""
    index: Dict[str, Any] = {"key": {}, "suffix": {}, "full": {}, "pairs": {}}
    births: Dict[Tuple[str, ...], Set[str]] = {}
    for pid, data in persons.items():
        for pair in surname_pairs([*data["names"], *data["full_names"]]):
            index["pairs"].setdefault(pair, set()).add(pid)
        for name in [*data["names"], *data["full_names"]]:
            key = name_key(name)
            if key:
                index["key"].setdefault(key, set()).add(pid)
                if len(key[1]) >= 2:
                    index["suffix"].setdefault((key[0], key[1][-2:]), set()).add(pid)
        for full in filter(None, map(full_name, data["full_names"])):
            index["full"].setdefault(full, set()).add(pid)
            births.setdefault(full, set()).update(data["births"])
    index["homonyms"] = {full for full, dates in births.items() if len(dates) > 1}
    return index


def _candidates(player: Dict[str, Any], index: Dict[str, Any]) -> Set[str]:
    found: Set[str] = set()
    for name in _names(player):
        key, full = name_key(name), full_name(name)
        if key:
            found |= index["key"].get(key, set())
            if len(key[1]) >= 3:                                              # FBCYL MARIA JOSE GARCIA LOPEZ is FEB's M. GARCIA LOPEZ
                found |= index["suffix"].get((key[0], key[1][-2:]), set())
        if full:
            found |= index["full"].get(full, set())
    return found


def _evidence(player: Dict[str, Any], person: Dict[str, List[str]], homonyms: Set[Tuple[str, ...]]) -> Optional[Tuple[str, List[str]]]:
    """What corroborates the only candidate: its club, or its full name (not one FEB repeats) with a birth that fits the category of the player."""
    shared = club_match(player.get("clubs", []), person.get("clubs", []))
    if shared:
        return CLUB_METHOD, shared
    same = sorted(({full_name(n) for n in player.get("names", [])} & {full_name(n) for n in person.get("full_names", [])}) - homonyms - {None})
    return (BIRTH_METHOD, list(same[0])) if same and age_fits(player, person) else None


def _unique_pair(player: Dict[str, Any], person: Dict[str, List[str]], pid: str, feb_pairs: Dict[Tuple[str, str], Set[str]], fbcyl_pairs: Dict[Tuple[str, str], Set[str]]) -> Optional[List[str]]:
    """The two surnames when they are UNIQUE: the only person of FEB (any initial, any sex) and the only player of FBCYL that has them, and both of the same KNOWN sex; ``None`` otherwise, also when the name
    has no pair (#1327). Every spelling of the player must be unique, so the answer does not depend on which one is read first."""
    pairs = surname_pairs(_names(player))
    if not set(player.get("genders", [])) & set(person.get("genders", [])):
        return None
    unique = pairs and all(feb_pairs.get(pair) == {pid} and fbcyl_pairs.get(pair) == {str(player["id"])} for pair in pairs)
    return list(sorted(pairs)[0]) if unique else None


def link_fbcyl(persons: Persons, players: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The links of FBCYL ``players`` (``fbcyl_players``) to FEB ``persons`` (``feb_persons``), sorted by external id. ``linked``: a single candidate that could be her (sex, category) and is corroborated by the
    club (``name+club``), by the full name and the birth (``name+birth``) or, with neither, because their last two surnames are the only ones of that pair in FEB and in FBCYL (``name+unique``, #1327).
    ``review``: several candidates, or one without evidence. A player with no candidate is not in the answer."""
    index = _index(persons)
    players = sorted(players, key=lambda p: str(p["id"]))
    fbcyl_pairs: Dict[Tuple[str, str], Set[str]] = {}
    for player in players:
        for pair in surname_pairs(_names(player)):
            fbcyl_pairs.setdefault(pair, set()).add(str(player["id"]))
    links: List[Dict[str, Any]] = []
    for player in players:
        fits = sorted(c for c in _candidates(player, index) if _could_be(player, persons[c]))
        if not fits:
            continue
        evidence = _evidence(player, persons[fits[0]], index["homonyms"]) if len(fits) == 1 else None
        if not evidence and len(fits) == 1:
            pair = _unique_pair(player, persons[fits[0]], fits[0], index["pairs"], fbcyl_pairs)
            evidence = (UNIQUE_METHOD, pair) if pair else None
        if evidence:
            links.append({"external": str(player["id"]), "status": "linked", "feb": fits[0], "method": evidence[0], "shared": evidence[1], "name": player.get("name"), "clubs": list(player.get("clubs", []))})
        else:
            candidates = [{"feb": c, "shared": club_match(player.get("clubs", []), persons[c].get("clubs", []))} for c in fits]
            links.append({"external": str(player["id"]), "status": "review", "feb": None, "method": REVIEW_METHOD, "shared": [], "name": player.get("name"), "clubs": list(player.get("clubs", [])),
                          "candidates": candidates[:_MAX_CANDIDATES]})
    return links
