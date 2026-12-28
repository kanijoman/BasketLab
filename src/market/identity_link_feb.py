"""The ids of FEB that are one person (#1407). FEB gives a player another ``idPlayer`` now and then, and the box and the roster of a team do not always use the same one: her career, her profile and the links
of the other sources were cut in two. ``link_feb`` finds them, ``links/feb.json`` says them as the other sources say theirs, and whoever reads the ids of FEB puts the one that stays in the place of the others.

Measured on the whole archive (docs/evaluaciones/2026-12-24_identidades.md and 2026-12-28_fichas-feb-y-nombres.md): two ids are one person with the same full name and date of birth in the rosters or in their pages
(#1412), or with names that may be the same (``fits_key``, #1424) in ONE team and season and no shirt number against it. The names of an id are the most complete ones of all its seasons, and one of them has to say all
the others: ``A. ANTOLIN`` may be ``ALBA ANTOLIN ORTIZ`` or ``A. ANTOLIN SANZ``, never both. Two ids that share a game are two people, and so are two with a record of their own. The decisions of the staff on a pair
(``decisions/links.json``, source ``feb``) win over both, and «it is not this person» is of the whole person, with the other ids she had when it was said (``aliases``, #1413): the ones that are left are still one, also
when the id that goes was the only thing that joined them (3 of the 45 cases of the archive), while nothing else says that they are two. Pure functions.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, Callable, DefaultDict, Dict, FrozenSet, Iterable, List, Mapping, Sequence, Set, Tuple

from src.market.feb_persons import competition_of_game
from src.market.link_names import NameKey, complete_keys, fits_key, holds_key, name_key
from src.market.season_rows import played_key
from src.utils.text import plain_words

SOURCE = "feb"
STAFF_METHOD, RECORD_METHOD, TEAM_METHOD, KEPT_METHOD = "staff", "name+birth", "name+team", "kept"

Pair = Tuple[str, str]
Group = Tuple[str, ...]


@dataclass
class _Seen:
    """What the games and the rosters say of each id."""
    games: DefaultDict[str, Set[int]] = field(default_factory=lambda: defaultdict(set))
    last: DefaultDict[str, List[Any]] = field(default_factory=lambda: defaultdict(lambda: ["", ()]))                       # the last season with a roster and the last game
    names: DefaultDict[str, Set[str]] = field(default_factory=lambda: defaultdict(set))                                    # as the boxes write them
    keys: DefaultDict[str, Set[NameKey]] = field(default_factory=lambda: defaultdict(set))                                 # of every name, in the boxes, the rosters and the pages
    records: DefaultDict[str, Set[Tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))                      # the full name and the birth of the rosters and the pages
    squads: DefaultDict[Pair, DefaultDict[str, Set[str]]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(set)))           # {(season, team): {id: shirts}}

    def in_squad(self, season: Any, team: Any, pid: str, name: str, shirt: Any) -> None:
        self.keys[pid].update(k for k in [name_key(name)] if k)
        shirts = self.squads[(str(season), str(team))][pid]
        if shirt not in (None, ""):
            shirts.add(str(shirt).strip().lstrip("0") or "0")

    def record(self, row: Mapping[str, Any]) -> None:
        """A row of a roster or of a page."""
        pid = str(row["person_id"])
        self.records[pid].add((str(row["name"]).strip(), str(row.get("birth") or "")))
        self.in_squad(row.get("season"), row.get("team_id"), pid, row["name"], row.get("dorsal"))


def _read(games: Iterable[Mapping[str, Any]], rosters: Iterable[Mapping[str, Any]], pages: Iterable[Mapping[str, Any]] = ()) -> _Seen:
    seen = _Seen()
    for number, game in enumerate(games):
        season, when = competition_of_game(dict(game))[1], played_key((game.get("HEADER") or {}).get("starttime"))
        for team in (game.get("BOXSCORE") or {}).get("TEAM") or []:
            for player in team.get("PLAYER") or []:
                if player.get("id") and player.get("name"):
                    pid = f"feb:{player['id']}"
                    seen.games[pid].add(number)
                    seen.names[pid].add(str(player["name"]).strip())
                    seen.last[pid][1] = max(seen.last[pid][1], when)
                    seen.in_squad(season, team.get("id"), pid, player["name"], player.get("no"))
    for row in rosters:
        if row.get("person_id") and row.get("name"):
            seen.record(row)
            last = seen.last[str(row["person_id"])]
            last[0] = max(last[0], str(row.get("season") or ""))
    for row in pages:                                    # their season is the one they were asked with, not one with a roster
        if row.get("person_id") and row.get("name"):
            seen.record(row)
    return seen


def _same_record(seen: _Seen) -> List[Pair]:
    """The ids with the same full name (no accents, any order of the words) and date of birth in the rosters."""
    ids: DefaultDict[Tuple[Tuple[str, ...], str], Set[str]] = defaultdict(set)
    for pid, records in seen.records.items():
        for name, birth in records:
            if birth:
                ids[(tuple(sorted(plain_words(name))), birth)].add(pid)
    return [pair for group in ids.values() for pair in combinations(sorted(group), 2)]


def _same_squad(seen: _Seen) -> Dict[Pair, bool]:
    """The ids that a team has in one season and whose names may be the same (``fits_key``), and whether their shirts let them be one person: the same in some squad (she may change it in another), or never both known."""
    answers: DefaultDict[Pair, List[Any]] = defaultdict(list)
    names = {pid: complete_keys(keys) for pid, keys in seen.keys.items()}
    for squad in seen.squads.values():
        by_initial: DefaultDict[str, Set[str]] = defaultdict(set)
        for pid in squad:
            for initial, _surnames in names[pid]:
                by_initial[initial].add(pid)
        for one, other in sorted({pair for ids in by_initial.values() for pair in combinations(sorted(ids), 2)}):
            if any(fits_key(a, b) for a in names[one] for b in names[other]):
                mine, theirs = squad[one], squad[other]
                answers[(one, other)].append(bool(mine & theirs) if mine and theirs else None)
    return {pair: any(said) or all(answer is None for answer in said) for pair, said in answers.items()}


def _one_name(seen: _Seen, parts: List[Group]) -> bool:
    """Whether one of the names says all the others. Each pair may fit and the whole not: two people whose name begins like the short one of a third id."""
    names = [complete_keys(key for pid in part for key in seen.keys[pid]) for part in parts]
    return any(all(any(holds_key(name, key) for key in keys) for keys in names) for name in set().union(*names))


def _connected(pairs: Iterable[Pair]) -> List[Group]:
    """The ids that the pairs join, directly or through others."""
    near: DefaultDict[str, Set[str]] = defaultdict(set)
    for one, other in pairs:
        near[one].add(other)
        near[other].add(one)
    found: Dict[str, Group] = {}
    for start in sorted(near):
        if start in found:
            continue
        group, queue = {start}, [start]
        while queue:
            new = near[queue.pop()] - group
            group |= new
            queue.extend(new)
        found.update(dict.fromkeys(group, tuple(sorted(group))))
    return sorted(set(found.values()))


def _joined(groups: Sequence[Group], pairs: Iterable[Pair], one_person: Callable[[List[Group]], bool]) -> List[Group]:
    """The groups after a new proof (``pairs``). What it connects is joined whole or not at all: when all of it cannot be ``one_person``, nothing says which pair is the wrong one."""
    before = {pid: group for group in groups for pid in group}
    out: List[Group] = []
    for connected in _connected([*((group[0], pid) for group in groups for pid in group[1:]), *pairs]):
        parts = sorted({before.get(pid, (pid,)) for pid in connected})
        out.extend([connected] if len(parts) == 1 or one_person(parts) else [part for part in parts if len(part) > 1])
    return out


def _apart(parts: List[Group], pairs: Set[FrozenSet[str]]) -> bool:
    """Whether joining the parts puts together two ids that are one of the ``pairs``: the ones that something says are two people."""
    return any(frozenset((a, b)) in pairs for one, other in combinations(parts, 2) for a in one for b in other)


def _decided(decisions: Iterable[Mapping[str, Any]]) -> Tuple[List[Pair], Set[FrozenSet[str]], List[Pair]]:
    """``(linked, rejected, kept)``: the pairs the staff says are one person, the ones it says are two and, of each person it took an id out of, the ids it left in."""
    linked: List[Pair] = []
    rejected: Set[FrozenSet[str]] = set()
    kept: List[Pair] = []
    for decision in decisions:
        if decision["status"] == "linked":
            linked.append((decision["external"], decision["feb"]))
        else:
            aliases = decision.get("aliases", ())
            rejected |= {frozenset((decision["external"], feb)) for feb in (decision["feb"], *aliases)}
            kept += [(decision["feb"], alias) for alias in aliases]
    return linked, rejected, kept


def link_feb(games: Iterable[Mapping[str, Any]], rosters: Iterable[Mapping[str, Any]], decisions: Iterable[Mapping[str, Any]] = (), pages: Iterable[Mapping[str, Any]] = ()) -> List[Dict[str, Any]]:
    """The ids that are somebody under another id, sorted: ``[{external, status: linked, feb, method, name, teams}]``, where ``feb`` is the id that stays (the one of the last roster, then of the last game, then the
    greatest) and ``teams`` the ``[season, team id]`` where the other one was. ``games`` are the ones of FEB with their ``_collection``, ``decisions`` those of the source ``feb`` and ``pages`` the rows of who is on no
    roster (``roster_store.unlisted``)."""
    seen = _read(games, rosters, pages)
    known, squads, (linked, rejected, kept) = {*seen.games, *seen.records}, _same_squad(seen), _decided(decisions)
    other_shirt = {frozenset(pair) for pair, fit in squads.items() if not fit}

    def can_be_one(parts: List[Group]) -> bool:
        ids = [pid for part in parts for pid in part]
        shared = sum(len(seen.games.get(pid, ())) for pid in ids) != len(set().union(*(seen.games.get(pid, ()) for pid in ids)))
        return not shared and not _apart(parts, rejected)

    def nothing_against(parts: List[Group]) -> bool:
        one_record = sum(1 for part in parts if any(pid in seen.records for pid in part)) <= 1
        return one_record and can_be_one(parts) and not _apart(parts, other_shirt) and _one_name(seen, parts)

    proofs: List[Tuple[str, List[Pair], Callable[[List[Group]], bool]]] = [
        (STAFF_METHOD, [pair for pair in linked if known >= set(pair)], lambda parts: not _apart(parts, rejected)),
        (RECORD_METHOD, _same_record(seen), can_be_one),
        (TEAM_METHOD, [pair for pair, fit in squads.items() if fit], nothing_against),
        (KEPT_METHOD, [pair for pair in kept if known >= set(pair)], nothing_against)]
    groups: List[Group] = []
    method: Dict[str, str] = {}
    for name, proof, one_person in proofs:
        groups = _joined(groups, [pair for pair in proof if frozenset(pair) not in rejected], one_person)          # what the staff rejects proves nothing: it does not drag the others apart
        method = {**{pid: name for group in groups for pid in group}, **method}
    links = []
    for group in groups:
        stays = max(group, key=lambda pid: (*seen.last[pid], len(pid), pid))
        links += [{"external": pid, "status": "linked", "feb": stays, "method": method[pid], "name": min((n for n, _ in seen.records.get(pid, ())), default=None) or min(seen.names[pid], default=None),
                   "teams": sorted([season, team] for (season, team), squad in seen.squads.items() if pid in squad)} for pid in group if pid != stays]
    return sorted(links, key=lambda link: link["external"])
