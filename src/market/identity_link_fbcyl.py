"""The link of the players of FBCYL to the person of FEB (#978).

FBCYL has no date of birth: the name key finds the candidates, the sex, the category of the player and the given name, when both sides write it, discard those that cannot be her, and something else has to corroborate
the one that is linked: the club, the full name with a birth that fits, two clubs that go together or surnames nobody else has. Measured on the whole archive (docs/evaluaciones/2026-11-18_enlace-fiba-feb.md and
2026-12-24_identidades.md). Pure functions, no I/O.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from src.market.feb_persons import Persons
from src.market.link_ages import SENIOR, age_fits
from src.market.link_clubs import club_match
from src.market.link_names import another_given_name, full_name, name_key, surname_pairs
from src.market.link_population import MAX_STRANGERS, PartnerClubs, clubs_together, count_names, partner_clubs, strangers

CLUB_METHOD, BIRTH_METHOD, PARTNER_METHOD, UNIQUE_METHOD, REVIEW_METHOD = "name+club", "name+birth", "name+partner", "name+unique", "name"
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


def _index(persons: Persons, players: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """The persons by name key, by the last two surnames (for a compound given name), by full name, the full names FEB gives to persons with different dates of birth (homonyms: no evidence), how common each surname is
    and the players of FBCYL by their two surnames."""
    index: Dict[str, Any] = {"key": {}, "suffix": {}, "full": {}, "pairs": {}, "fbcyl_pairs": {}, "counts": count_names(persons)}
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
    for player in players:
        for pair in surname_pairs(_names(player)):
            index["fbcyl_pairs"].setdefault(pair, set()).add(str(player["id"]))
    return index


def _candidates(player: Dict[str, Any], persons: Persons, index: Dict[str, Any]) -> List[str]:
    """The persons with the name of the player that could be her, sorted."""
    found: Set[str] = set()
    for name in _names(player):
        key, full = name_key(name), full_name(name)
        if key:
            found |= index["key"].get(key, set())
            if len(key[1]) >= 3:                                              # FBCYL MARIA JOSE GARCIA LOPEZ is FEB's M. GARCIA LOPEZ
                found |= index["suffix"].get((key[0], key[1][-2:]), set())
        if full:
            found |= index["full"].get(full, set())
    return sorted(pid for pid in found if _could_be(player, persons[pid]))


def _same_full_names(player: Dict[str, Any], person: Dict[str, List[str]]) -> Set[Tuple[str, ...]]:
    return {full for full in map(full_name, _names(player)) if full} & {full_name(name) for name in person["full_names"]}


def _unique_pair(player: Dict[str, Any], pid: str, person: Dict[str, List[str]], index: Dict[str, Any]) -> List[str]:
    """The two surnames when they are UNIQUE: the only person of FEB (any initial, any sex) and the only player of FBCYL that has them, and both of the same KNOWN sex; empty otherwise, also when the name has no pair
    (#1327) and when both surnames are so common that a stranger could have them (#1408). Every spelling of the player must be unique, so the answer does not depend on which one is read first."""
    pairs = sorted(surname_pairs(_names(player)))
    if not pairs or not set(player.get("genders", [])) & set(person["genders"]) or strangers(_names(player), index["counts"]) >= MAX_STRANGERS:
        return []
    unique = all(index["pairs"].get(pair) == {pid} and index["fbcyl_pairs"].get(pair) == {str(player["id"])} for pair in pairs)
    return list(pairs[0]) if unique else []


def _proofs(player: Dict[str, Any], pid: str, person: Dict[str, List[str]], index: Dict[str, Any], partners: PartnerClubs) -> Dict[str, List[str]]:
    """What corroborates that a candidate is the player, ``{method: what they share}`` with the strongest first (the first one is the method of the link): her club; her full name, not one FEB repeats, with a birth that
    fits the category of the player; two clubs that go together (``partner_clubs``, #1408); and her unique surnames."""
    clubs, full = player.get("clubs", []), sorted(_same_full_names(player, person) - index["homonyms"])
    found = {
        CLUB_METHOD: club_match(clubs, person["clubs"]),
        BIRTH_METHOD: list(full[0]) if full and age_fits(player, person) else [],
        PARTNER_METHOD: clubs_together(clubs, pid, person["clubs"], partners),
        UNIQUE_METHOD: _unique_pair(player, pid, person, index),
    }
    return {method: shared for method, shared in found.items() if shared}


def _her(player: Dict[str, Any], persons: Persons, proofs: Dict[str, Dict[str, List[str]]]) -> Optional[str]:
    """The candidate that is the player (#1408): the only one with a proof or, of several, the only one with her club AND her full name. ``None``: a person decides."""
    proved = [pid for pid, found in proofs.items() if found]
    if len(proved) > 1:
        proved = [pid for pid in proved if CLUB_METHOD in proofs[pid] and _same_full_names(player, persons[pid])]
    return proved[0] if len(proved) == 1 else None


def _link(player: Dict[str, Any], persons: Persons, candidates: List[str], index: Dict[str, Any], partners: PartnerClubs) -> Dict[str, Any]:
    clubs = list(player.get("clubs", []))
    proofs = {pid: _proofs(player, pid, persons[pid], index, partners) for pid in candidates}
    her = _her(player, persons, proofs)
    others = [{"feb": pid, "shared": proofs[pid].get(CLUB_METHOD, [])} for pid in candidates if pid != her][:_MAX_CANDIDATES]
    method, shared = next(iter(proofs[her].items())) if her else (REVIEW_METHOD, [])
    return {"external": str(player["id"]), "status": "linked" if her else "review", "feb": her, "method": method, "shared": shared, "name": player.get("name"), "clubs": clubs,
            **({"candidates": others} if others else {})}


def link_fbcyl(persons: Persons, players: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The links of FBCYL ``players`` (``fbcyl_players``) to FEB ``persons`` (``feb_persons``), sorted by external id. ``linked``: a candidate that could be her (name, sex, category) and that is the only one something
    corroborates (``_proofs``): the club (``name+club``), the full name and the birth (``name+birth``), clubs that go together (``name+partner``) or surnames only she has in FEB and in FBCYL (``name+unique``, #1327).
    ``review``: several with a proof, or none. The ``candidates`` of a link are the ones that were not her (#1418). A player with no candidate is not in the answer. The links are made twice: the clubs that go together
    are the ones of the links that do not need them."""
    players = sorted(players, key=lambda p: str(p["id"]))
    index = _index(persons, players)
    candidates = [(player, found) for player in players if (found := _candidates(player, persons, index))]
    known = [(player.get("clubs", []), link["feb"], persons[link["feb"]]["clubs"]) for player, found in candidates if (link := _link(player, persons, found, index, {}))["feb"]]
    partners = partner_clubs(known)
    return [_link(player, persons, found, index, partners) for player, found in candidates]
