"""The Talent row (B2, #878): the games of a player summed per competition, season and TEAM.

The team is part of the statistics (the context of the minutes changes), so a transfer inside a competition is two rows, never one blended row; the phases and groups of the same
competition are one row that lists them. Input is what ``local_data.export.export_collection`` already makes of a collection (FEB and FBCYL player rows, one per player and game), so the
two formats go through the same pipelines the web reads and nothing is computed twice. Minutes are SECONDS for both: FEB's ``min`` is, FBCYL's ``timePlayed`` is whole minutes (measured on
the archive: a team adds up to 12,000 in FEB and to 200 in FBCYL for 5 x 40 minutes), so it is multiplied by 60 here and nowhere else.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from src.market.bio import HEIGHT_CONFLICT_CM, canonical_position, normalize_height, position_group, source_rank
from src.market.bio_decisions import apply_decisions
from src.market.competitions import EXTERNAL_TALENT
from src.market.countries import country, nationalities
from src.market.person_ids import one_id
from src.utils.sources import person_id

COUNTS = ("pts", "p1m", "p1a", "p2m", "p2a", "p3m", "p3a", "assist", "ro", "rd", "rt", "st", "to", "bs", "pf", "rf", "val", "pllss")
FBCYL_SECONDS_PER_MINUTE = 60



_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_FEB_START = re.compile(r"^(\d{2})-(\d{2})-(\d{4}) - (\d{2}):(\d{2})$")
_FBCYL_START = re.compile(r"^([A-Za-z]{3}) (\d{1,2}), (\d{4})")


def played_key(starttime: Any) -> Tuple[int, ...]:
    """When a game was played, to sort by it as the web does (``aggregateTeams.parsePlayed``): FEB's ``dd-mm-yyyy - HH:MM`` and FBCYL's ``Mon d, yyyy``; a date that cannot be read goes
    FIRST (the oldest), as in the web."""
    text = str(starttime or "")
    feb = _FEB_START.match(text)
    if feb:
        d, mo, y, h, mi = (int(v) for v in feb.groups())
        return (1, y, mo, d, h, mi)
    fbcyl = _FBCYL_START.match(text)
    if fbcyl and fbcyl.group(1) in _MONTHS:
        return (1, int(fbcyl.group(3)), _MONTHS.index(fbcyl.group(1)) + 1, int(fbcyl.group(2)), 0, 0)
    return (0,)

def _number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _whole(value: float) -> Any:
    return int(value) if float(value).is_integer() else value


def _person(row: Mapping[str, Any], league: str, links: Mapping[str, str]) -> str:
    if league in EXTERNAL_TALENT:
        return str(row["player_id"])          # the canonical documents of an external source already carry the prefix of their ids (``ncaa:401``, #884)
    fbcyl = league == "fbcyl"          # the same rule as the zones (``zones.zone_table``): the two tables of a competition name a player the same way
    return one_id(person_id("fbcyl" if fbcyl else "feb", row["player_uuid"] if fbcyl else row["player_id"]), links)


def season_player_rows(parts: Iterable[Tuple[str, Mapping[str, Any]]], links: Optional[Mapping[str, str]] = None) -> List[Dict[str, Any]]:
    """``[{person_id, name, team_id, team_name, league, groups, games, minutes, <counts>}]`` of one competition and season, sorted by person and team.

    ``parts`` is ``(group label, export payload)`` for each collection of the competition (the payload of ``export_collection(..., played_only=False)``: it keeps the players with no minutes). A row
    without minutes is not a game of the player. If nobody of his team has minutes in that game, the box did not record them (about half of the youth games of FBCYL): it is counted apart
    (``games_without_minutes``, #1182), not lost without a mark. A player who simply did not play (his team does have minutes) has no game and no mark, and one with no game with minutes at all has no row.
    A person of FEB with several ids is one player, under the id that stays (``links``, #1407)."""
    totals: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for group, payload in parts:
        league = payload.get("league", "feb")
        scale = FBCYL_SECONDS_PER_MINUTE if league == "fbcyl" else 1
        recorded = {(str(r["match_id"]), str(r["team_id"])) for r in payload["player_rows"] if _number(r.get("minutes")) > 0}          # the games of a team with minutes in its box
        for row in payload["player_rows"]:
            minutes = _number(row.get("minutes")) * scale
            unrecorded = minutes <= 0 and (str(row["match_id"]), str(row["team_id"])) not in recorded
            if minutes <= 0 and not unrecorded:
                continue                                                  # did not play
            key = (_person(row, league, links or {}), str(row["team_id"]))
            entry = totals.setdefault(key, {"league": league, "groups": set(), "last": (), "teams": Counter(), "games": 0, "games_without_minutes": 0, "minutes": 0.0, **{c: 0.0 for c in COUNTS}})
            if unrecorded:
                entry["games_without_minutes"] += 1
                continue
            entry["groups"].add(group)
            entry["last"] = max(entry["last"], (played_key(row.get("starttime")), str(row.get("player_name") or "")))      # #1163: the name of the last game
            entry["teams"][str(row.get("team_name") or "")] += 1
            entry["games"] += 1
            entry["minutes"] += minutes
            for field in COUNTS:
                entry[field] += _number(row.get(field))
    out = []
    for (person, team), e in sorted(totals.items()):
        if not e["games"]:
            continue                                                  # only games without minutes: no row (the entry only existed to count them)
        out.append({"person_id": person, "name": e["last"][1], "team_id": team,
                    "team_name": min(e["teams"].items(), key=lambda kv: (-kv[1], kv[0]))[0], "league": e["league"], "groups": sorted(e["groups"]),
                    "games": e["games"], "games_without_minutes": e["games_without_minutes"], "minutes": _whole(e["minutes"]), **{c: _whole(e[c]) for c in COUNTS}})
    return out


def _year(season: Any) -> int:
    try:
        return int(str(season))
    except ValueError:
        return 0


def _candidates(mine: List[Mapping[str, Any]], external: List[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """What the sources say of one person, all alike: the FEB roster rows (source ``feb``, with their team) and the external candidates (``external_bio``, one per season, no team; an NCAA roster
    row, ``ncaa_bio``, says its team, #1350)."""
    out = [{"source": "feb", "season": str(r.get("season")), "team": str(r["team_id"]), "row": r} for r in mine]
    out += [{"source": str(c.get("source") or ""), "season": str(c["season"]) if c.get("season") else None, "team": str(c["team"]) if c.get("team") else None, "row": c} for c in external]
    return out


def _order(c: Mapping[str, Any], season: str, team: str) -> Tuple[int, int, int, int, str, str]:
    """The MOST RECENT season first, whatever the season of the row and the source (decision of 01/12/2026: it replaces the closest season of #996 and «FEB wins» of #979; an unknown season
    is the last resort); a tie goes to the team of the row, then the source of higher priority."""
    known = 0 if c["season"] else 1
    return (known, -_year(c["season"]) if c["season"] else 0, 0 if c["team"] == team else 1, source_rank(c["source"]), c["source"], str(c["team"]))


def _label(c: Mapping[str, Any]) -> str:
    """Where a value came from: ``season:team`` for a FEB roster, ``source:season`` for an external source (``source`` alone if it does not say the season)."""
    return f"{c['season']}:{c['team']}" if c["source"] == "feb" else f"{c['source']}:{c['season']}" if c["season"] else c["source"]


def _highest(candidates: List[Dict[str, Any]], read: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
    """The highest value ``read`` finds and its candidate (the first in order on a tie): the height never decreases, and FEB repeats one height in every season (decision of 01/12/2026)."""
    found = [(read(c["row"]), i, c) for i, c in enumerate(candidates)]
    found = [(v, i, c) for v, i, c in found if v is not None]
    if not found:
        return None, None
    value, _, candidate = max(found, key=lambda f: (f[0], -f[1]))
    return value, candidate


def _first(candidates: List[Dict[str, Any]], read: Any) -> Tuple[Any, Optional[Dict[str, Any]]]:
    """The first value ``read`` finds in the candidates (None where nobody says it) and the candidate it came from."""
    for c in candidates:
        value = read(c["row"])
        if value is not None:
            return value, c
    return None, None


_READS = {"full_name": lambda r: r.get("name") or None, "birth": lambda r: r.get("birth") or None, "nationality": lambda r: country(r.get("nationality")),
          "height": lambda r: normalize_height(r.get("height")), "position": lambda r: canonical_position(r.get("position"))}


def _agrees(field: str, value: Any, other: Any) -> bool:
    if other is None:
        return False
    return abs(other - value) <= HEIGHT_CONFLICT_CM if field == "height" else other == value


def _trust(field: str, value: Any, ordered: List[Dict[str, Any]], read: Any) -> str:
    """How far the chosen ``value`` can be trusted (#1316): ``verified`` when two or more DIFFERENT sources say it (the rosters of FEB of many seasons are one source: it repeats its height), ``declared`` for a
    position only FEB says (FEB leaves it to the club), else ``single``. A decision of the staff replaces it with ``staff`` (``bio_decisions``)."""
    sources = {c["source"] for c in ordered if _agrees(field, value, read(c["row"]))}
    if len(sources) >= 2:
        return "verified"
    return "declared" if field == "position" and sources == {"feb"} else "single"


def _bio_of(row: Mapping[str, Any], mine: List[Mapping[str, Any]], season: str, external: List[Mapping[str, Any]], borrowed: bool = False) -> Dict[str, Any]:
    """The bio of one row, FIELD BY FIELD (#910, #996): every source says it (FEB rosters of any season and team, linked external players) and the MOST RECENT season wins (``_order``,
    decision of 01/12/2026), because position and nationality change with the years; the height is the HIGHEST any source says (it never decreases); ``bio_from`` says where a value came from when it is not the roster of the row. The date of birth does not change: a different one
    is in ``bio_conflict``. ``nationalities`` lists every different passport (closest first), ``nationality`` is the first. Formation and shirt number belong to the team and the season:
    they come from that roster, or from another team of the season, never from another season, and never from the FEB club of a ``borrowed`` bio (a FBCYL player linked to a FEB person)."""
    team = str(row["team_id"])
    ordered = sorted(_candidates(mine, external), key=lambda c: _order(c, season, team))
    fields: Dict[str, Any] = {}
    origin: Dict[str, str] = {}
    trust: Dict[str, str] = {}
    for field, read in _READS.items():
        fields[field], found = (_highest if field == "height" else _first)(ordered, read)
        if found is not None and field != "full_name" and (found["season"], found["team"]) != (season, team):
            origin[field] = _label(found)
        if found is not None and field != "full_name":
            trust[field] = _trust(field, fields[field], ordered, read)
    fields["position_group"] = position_group(fields["position"]) if fields["position"] else _first(ordered, lambda r: position_group(r.get("position")))[0]       # the group of the chosen position; a source that only says G/F/C fills it when none says one (review of #1373)
    fields["nationalities"] = nationalities(c["row"].get("nationality") for c in ordered)
    fields["bio_conflict"] = ["birth"] if len({c["row"].get("birth") for c in ordered if c["row"].get("birth")}) > 1 else []
    same_season = [] if borrowed else [c for c in ordered if c["source"] == "feb" and c["season"] == season]
    fields["formacion"], _ = _first(same_season, lambda r: r.get("formacion"))
    fields["dorsal"], _ = _first(same_season, lambda r: r.get("dorsal"))
    return {**fields, "bio_from": origin, "bio_trust": trust}


def attach_bio(rows: Iterable[Mapping[str, Any]], roster: Iterable[Mapping[str, Any]], season: str, external: Optional[Mapping[str, List[Mapping[str, Any]]]] = None,
               linked: Optional[Mapping[str, str]] = None, decisions: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[Dict[str, Any]]:
    """The rows with ``full_name`` and the bio of the FEB rosters (``roster_sweep``, every season) and of the linked external players (``external``, #979): birth date, height (cm), position, nationality(ies), formacion and shirt number.

    Each field is resolved on its own, by the closest season (``_bio_of``); what nobody says is None, never a guess (FBCYL has no roster). ``position_group`` (G/F/C) is the coarse position every source can say.
    ``linked`` is ``{person id: FEB person id}`` of the ``linked`` identity links (#996): such a row says ``linked_to`` (its own ``person_id`` is not rewritten) and takes the bio of the FEB person; when two person ids of the rows share one FEB person none takes it and each lists the others in ``link_conflict``.
    ``decisions`` is ``{person id: {field: decision}}`` of the staff (``bio_decisions``, #1027): the decided fields beat every source, by the FEB person of a linked row first and then by the row's own id, and say ``staff`` in ``bio_from``."""
    by_person: Dict[str, List[Mapping[str, Any]]] = {}
    for r in roster:
        by_person.setdefault(r["person_id"], []).append(r)
    external, linked, decisions = external or {}, linked or {}, decisions or {}
    rows = list(rows)
    clashes = _link_clashes(rows, linked)
    out = []
    for row in rows:
        clash = clashes.get(row["person_id"], [])
        feb = None if clash else linked.get(row["person_id"])
        who = feb or row["person_id"]
        bio = _bio_of(row, by_person.get(who, []), str(season), list(external.get(who, [])), borrowed=feb is not None)
        bio = apply_decisions(bio, {**decisions.get(row["person_id"], {}), **decisions.get(who, {})})
        out.append({**row, **bio, "linked_to": feb, "link_conflict": clash})
    return out


def _link_clashes(rows: Iterable[Mapping[str, Any]], linked: Mapping[str, str]) -> Dict[str, List[str]]:
    """``{person id: the other person ids linked to the same FEB person}`` among the rows of one competition and season (#1129): two FBCYL uuids of the same category and season are two people (they may
    even share a game), so none of them takes the link; it waits in the review queue. A transfer is one person id in two rows, not a clash."""
    by_feb: Dict[str, set] = {}
    for pid in {r["person_id"] for r in rows}:
        if linked.get(pid):
            by_feb.setdefault(linked[pid], set()).add(pid)
    return {pid: sorted(group - {pid}) for group in by_feb.values() if len(group) > 1 for pid in group}
