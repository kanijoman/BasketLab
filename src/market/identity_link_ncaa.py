"""The link of the NCAA players with the persons of FEB (#1293), always to ``review``: the staff confirms (``linked`` needs the queue of #980).

The games of the NCAA carry no date of birth, so the link has no proof as strong as FIBA's or ACB's. What it has: the NAME as ESPN writes it, the BIRTH COUNTRY and the YEAR OF COLLEGE of the roster
of ESPN (``ncaa_page.parse_roster``, ``ncaa_roster_sweep``) and, from FEB, the birth and nationality of the rosters and the seasons the person played. A candidate is a person of FEB of the same sex
with the same name that does not contradict any of them. Pure functions.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from src.market.countries import known_country, nationalities
from src.market.link_names import PARTICLES
from src.utils.text import plain_words

_SUFFIXES = frozenset({"JR", "SR", "II", "III", "IV", "V"})              # ``Silas Demary Jr.``: a generation, not a surname


def _tokens(name: Any) -> List[str]:
    """The words of a name: upper case, no accents, no signs, no suffix of generation and no particle (the same on both sides, so ``Jana El Alfy`` is ``JANA ALFY`` for both)."""
    return [w for w in plain_words(name) if w not in _SUFFIXES and w not in PARTICLES and len(w) > 1]


def _in_order(shared: List[str], words: List[str]) -> bool:
    it = iter(words)
    return all(any(w == s for w in it) for s in shared)


def same_person_name(ncaa: Any, feb: Any) -> bool:
    """Whether the name ESPN gives a player and the full name of a FEB person can be the same one. The given name must be THE SAME (the initial that FBCYL's link accepts would join Silvia and Sergio);
    ESPN keeps the first surname only or the compound given name, FEB the two surnames, so the last word of one has to be a surname of the other, the shared surnames in the same order, and a name of
    two words (given name and one surname) has to be the FIRST surname of the FEB person. A name of one word is not a name."""
    mine, theirs = _tokens(ncaa), _tokens(feb)
    if len(mine) < 2 or len(theirs) < 2 or mine[0] != theirs[0]:
        return False
    (short, long_) = (mine, theirs) if len(mine) <= len(theirs) else (theirs, mine)
    if len(short) == 2:
        return short[1] == long_[1]
    shared = [w for w in short[1:] if w in long_[1:]]
    return bool(shared) and short[-1] in long_[1:] and _in_order(shared, long_[1:])


METHOD = "name+origin+age"
MAX_CANDIDATES = 5
# The age of a player at the start of a season (the season year minus the year of birth) minus her year of college (1 freshman .. 4 senior). Measured on the 158 pairs of 04/12/2026 with the same name,
# ESPN's country Spain and FEB's nationality ESPAÑA: 92 have 16, 17 have 17, 6 have 18, 3 have 19 and 8 have 15; the 30 below 15 are FEB's children with the same name as a player.
AGE_OVER_YEARS = range(15, 20)
CONTINUITY_GAP = range(1, 3)                      # seasons between the last one in FEB and the first one in the NCAA: S and S+1 (measured: 1 in 42 pairs, 2 in 39, then 40 with 3 and more)


def ncaa_players(rosters: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """``{id, names, sex, seasons: {season: year of college}, countries}`` of the players of the NCAA rosters (``ncaa_roster_sweep``), once each, sorted by id."""
    out: Dict[str, Dict[str, Any]] = {}
    for row in rosters:
        player = out.setdefault(str(row["person_id"]), {"id": str(row["person_id"]), "names": set(), "sex": row.get("sex"), "seasons": {}, "countries": set()})
        if row.get("name"):
            player["names"].add(str(row["name"]))
        if row.get("country"):
            player["countries"].add(str(row["country"]))
        player["seasons"][int(row["season"])] = row.get("years")
    return [{**p, "names": sorted(p["names"]), "countries": sorted(p["countries"])} for _, p in sorted(out.items())]


def with_roster_facts(persons: Mapping[str, Dict[str, List[str]]], rosters: Iterable[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """The FEB persons (``feb_persons``) with the seasons they played and their nationalities, from the FEB rosters."""
    extra: Dict[str, Dict[str, Set[Any]]] = {}
    for row in rosters:
        facts = extra.setdefault(str(row.get("person_id")), {"seasons": set(), "nationalities": set()})
        if str(row.get("season") or "").isdigit():
            facts["seasons"].add(int(row["season"]))
        facts["nationalities"].update(nationalities([row.get("nationality")]))
    return {pid: {**data, "seasons": sorted(extra.get(pid, {}).get("seasons", ())), "nationalities": sorted(extra.get(pid, {}).get("nationalities", ()))} for pid, data in persons.items()}


_USA = known_country("USA")
_CONGOS = {known_country("COG"), known_country("COD")}          # ESPN writes «Congo» for the two (10 of its 11 were born in the Democratic Republic, #1405)


def _country_agrees(player: Mapping[str, Any], person: Mapping[str, Any]) -> Optional[bool]:
    """``True``: ESPN's country is a nationality of the FEB person; ``False``: it is not; ``None``: one of the two is not known, or ESPN only says the United States, which rules nobody out (a Spaniard can be born there)."""
    mine, theirs = {known_country(c) for c in player["countries"]} - {None}, set(person.get("nationalities") or ())
    if mine and theirs and (mine & theirs or (mine & _CONGOS and theirs & _CONGOS)):
        return True
    return False if mine - {_USA} and theirs else None


def _age_agrees(player: Mapping[str, Any], person: Mapping[str, Any]) -> Optional[bool]:
    """Whether the year of birth of the FEB person gives the age that the year of college of the player in some season says (``AGE_OVER_YEARS``); ``None`` without a birth or a year of college."""
    births = {int(b[:4]) for b in person.get("births", []) if str(b)[:4].isdigit()}
    seasons = [(s, y) for s, y in player["seasons"].items() if isinstance(y, int)]
    if not births or not seasons:
        return None
    return any(s - b - y in AGE_OVER_YEARS for s, y in seasons for b in births)


def _continuity(player: Mapping[str, Any], person: Mapping[str, Any]) -> Optional[bool]:
    """Whether the first season of the player in the NCAA follows the last one of the person in FEB (``CONTINUITY_GAP``); ``None`` when FEB has no season of her."""
    if not person.get("seasons") or not player["seasons"]:
        return None
    return (min(player["seasons"]) - max(person["seasons"])) in CONTINUITY_GAP


def _evidence(player: Mapping[str, Any], person: Mapping[str, Any]) -> Optional[List[str]]:
    """What the player and the person have in common, or ``None`` when something rules the person out (another sex, another country or an age that does not fit) or nothing but the name speaks for her:
    the country, or the age together with the continuity of the seasons."""
    sexes = set(person.get("genders", []))
    country, age, continuity = _country_agrees(player, person), _age_agrees(player, person), _continuity(player, person)
    if (player.get("sex") and sexes and player["sex"] not in sexes) or country is False or age is False:
        return None
    found = ["name", *(["country"] if country else []), *(["age"] if age else []), *(["continuity"] if continuity else [])]
    return found if country or (age and continuity) else None


def link_ncaa(persons: Mapping[str, Dict[str, Any]], players: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The links of the NCAA ``players`` (``ncaa_players``) to the FEB ``persons`` (``with_roster_facts``), sorted by external id. ``linked`` (#1329): a single candidate FEB person with the country AND the age
    of the player in common (the continuity of the seasons adds but is not required) who is not the single candidate of another player; the rest is ``review`` (the staff decides): the candidates, the ones
    with more proofs first. A player with no candidate is not in the answer."""
    by_given: Dict[str, List[str]] = {}
    for pid, data in persons.items():
        for full in data.get("full_names", []):
            words = _tokens(full)
            if len(words) >= 2:
                by_given.setdefault(words[0], []).append(pid)
    candidates: List[Any] = []
    for player in sorted(players, key=lambda p: str(p["id"])):
        found: Dict[str, List[str]] = {}
        for name in player["names"]:
            words = _tokens(name)
            for pid in sorted(set(by_given.get(words[0], [])) if words else ()):
                if pid not in found and any(same_person_name(name, full) for full in persons[pid]["full_names"]):
                    evidence = _evidence(player, persons[pid])
                    if evidence:
                        found[pid] = evidence
        if found:
            candidates.append((player, sorted(found.items(), key=lambda kv: (-len(kv[1]), kv[0]))))
    claimed = Counter(ranked[0][0] for _, ranked in candidates if len(ranked) == 1)             # the players that have a person as their only candidate
    links: List[Dict[str, Any]] = []
    for player, ranked in candidates:
        base = {"external": str(player["id"]), "method": METHOD}
        pid, evidence = ranked[0]
        if len(ranked) == 1 and {"country", "age"} <= set(evidence) and claimed[pid] == 1:
            links.append({**base, "status": "linked", "feb": pid, "shared": evidence, "name": player["names"][0]})       # the name stays: a rejection sends it to the queue (#980)
        else:
            links.append({**base, "status": "review", "feb": None, "shared": [], "name": player["names"][0], "candidates": [{"feb": p, "shared": ev} for p, ev in ranked[:MAX_CANDIDATES]]})
    return links
