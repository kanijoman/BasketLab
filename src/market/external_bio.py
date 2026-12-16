"""The bio an external source lends to a FEB person (#979): FIBA's birth, height and nationality of a player the identity link (``identity_link``, ``links/<source>.json``) says IS that person.

Only ``linked`` links are used; a ``review`` waits for the staff (#980). The candidates go through ``season_rows.attach_bio``, which lets FEB win and fills only what FEB leaves empty. Pure functions except ``read_games`` and ``read_external_bio``, which read the external archive;
the value of a field does not depend on the order of the games: the most said one, a tie to the smallest.
"""
from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional, Tuple

from src.market.bio import normalize_height

SOURCE = "fiba"
SOURCES = ("fiba", "acb", "ncaa")                   # the external sources that lend bio (the order of ``bio.SOURCE_PRIORITY`` decides who wins where two say a field)
NCAA_ROSTERS = "ncaa-rosters"                       # the NCAA lends from ESPN's rosters (``ncaa_roster_sweep``, #1350), not from its games, which carry no bio
FIELDS = ("birth", "height", "nationality", "position")          # a source that does not say a field (FIBA has no position) simply has none


def linked_persons(links: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    """``{external id: FEB person id}`` of the ``linked`` links of a ``links/<source>.json`` document (``None`` or without links: nothing)."""
    return {str(l["external"]): str(l["feb"]) for l in (links or {}).get("links", []) if l.get("status") == "linked" and l.get("feb")}


def _value(field: str, counts: Counter) -> str:
    """What a season says of a field: the most frequent value, but the HIGHEST height (it never decreases, decision of 01/12/2026; review of #1234)."""
    if field == "height":
        readable = [v for v in counts if normalize_height(v)]
        if readable:
            return max(readable, key=lambda v: (normalize_height(v), v))
    return min(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]


def external_bio(games: Iterable[Mapping[str, Any]], persons: Mapping[str, str], source: str = SOURCE) -> Dict[str, List[Dict[str, Any]]]:
    """``{FEB person id: [{source, season, birth, height, nationality, photo}]}``, ONE candidate per season, from the players of ``games`` (canonical documents, season in ``_season``) that ``persons`` links;
    a field no game of the season says is left out. Height and nationality change with the years, so each season keeps its own (#996). ``photo`` is the URL of the photo of the player in that source
    (#1232: FIBA by his id, ACB the one its games keep in ``logo``), for the photo of the most recent source (#1274)."""
    from src.external.player_photos import own_photo

    seen: Dict[Tuple[str, Optional[str]], Dict[str, Counter]] = {}
    photos: Dict[Tuple[str, Optional[str]], Counter] = {}
    for game in games:
        season = str(game["_season"]) if game.get("_season") else None
        for team in (game.get("BOXSCORE") or {}).get("TEAM") or []:
            for player in team.get("PLAYER") or []:
                pid = str(player.get("id"))
                if pid in persons:
                    counts = seen.setdefault((pid, season), {f: Counter() for f in FIELDS})
                    for field in FIELDS:
                        if player.get(field):
                            counts[field][str(player[field])] += 1
                    url = own_photo(source, "", pid, player.get("logo") or None)
                    if url:
                        photos.setdefault((pid, season), Counter())[url] += 1
    out: Dict[str, List[Dict[str, Any]]] = {}
    for (pid, season) in sorted(seen, key=lambda k: (k[0], k[1] or "")):
        values = {f: _value(f, c) for f, c in seen[(pid, season)].items() if c}
        if photos.get((pid, season)):
            values["photo"] = min(photos[(pid, season)].items(), key=lambda kv: (-kv[1], kv[0]))[0]
        if values:
            out.setdefault(persons[pid], []).append({"source": source, "season": season, **values})
    return out


def read_games(folder: Path) -> Iterator[Dict[str, Any]]:
    """The games of ``<source>/*.jsonl.gz`` of the external archive, in file order."""
    for path in sorted(Path(folder).glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)


def ncaa_bio(rosters: Iterable[Mapping[str, Any]], persons: Mapping[str, str]) -> Dict[str, List[Dict[str, Any]]]:
    """``{person id: [{source, season, team, height, position, nationality}]}`` of the rows of the NCAA rosters (#1350), one candidate per roster row: under the player's OWN id (an NCAA row with no link,
    or whose link clashes, shows what ESPN says of her; ``team`` is the one of her Talent rows, so her own roster is not «from another record») and, when ``persons`` links her, under the FEB person,
    with height, position and ESPN's photo of her (the most recent source wins, photo included, decision of 01/12/2026) only: ESPN's country is where she was BORN, not a passport, so it never becomes a nationality of a FEB person. A field ESPN does not say is left out."""
    from src.external.player_photos import own_photo
    from src.market.canonical import source_id

    out: Dict[str, List[Dict[str, Any]]] = {}
    for row in sorted(rosters, key=lambda r: (str(r["person_id"]), str(r.get("season") or ""), str(r.get("team_id") or ""))):
        pid = str(row["person_id"])
        team = source_id("ncaa", str(row["team_id"]).split(":")[-1]) if row.get("team_id") else None
        said = {k: v for k, v in (("height", row.get("height_cm")), ("position", row.get("position"))) if v}
        base = {"source": "ncaa", "season": str(row["season"]) if row.get("season") else None, "team": team}
        if said or row.get("country"):
            out.setdefault(pid, []).append({**base, **said, **({"nationality": row["country"]} if row.get("country") else {})})
        if pid in persons:                          # the photo needs only her id: a row with no height or position still lends it (review of #1373)
            out.setdefault(persons[pid], []).append({**base, **said, "photo": own_photo("ncaa", str(row.get("sex") or ""), pid)})
    return out


def read_ncaa_bio(root: Any) -> Dict[str, List[Dict[str, Any]]]:
    """``ncaa_bio`` of the external archive at ``root``: its ``ncaa-rosters/`` and the ``linked`` links of ``links/ncaa.json`` (no rosters: no bio; no links: each player only her own)."""
    from src.market.roster_store import read_rosters

    root = Path(root)
    if not (root / NCAA_ROSTERS).is_dir():
        return {}
    return ncaa_bio(read_rosters(root / NCAA_ROSTERS), read_person_links(root, "ncaa"))


def read_external_bio(root: Any, source: str = SOURCE) -> Dict[str, List[Dict[str, Any]]]:
    """``external_bio`` of the external archive at ``root``: its ``links/<source>.json`` and its ``<source>/`` games. Missing links or games are no bio, not an error (the links file is written by the
    workflow before the build); one that cannot be read raises, so a broken file is not published as 'no bio'."""
    if source == "ncaa":
        return read_ncaa_bio(root)
    root = Path(root)
    path = root / "links" / f"{source}.json"
    if not path.is_file() or not (root / source).is_dir():
        return {}
    return external_bio(read_games(root / source), linked_persons(json.loads(path.read_text(encoding="utf-8"))), source)


def read_external_bios(root: Any, sources: Iterable[str] = SOURCES) -> Dict[str, List[Dict[str, Any]]]:
    """``read_external_bio`` of every source that has links and games, merged: ``{FEB person id: [candidates]}``, the candidates of each person sorted by source and season (a source with nothing yet adds nothing)."""
    merged: Dict[str, List[Dict[str, Any]]] = {}
    for source in sources:
        for person, candidates in read_external_bio(root, source).items():
            merged.setdefault(person, []).extend(candidates)
    return {person: sorted(candidates, key=lambda c: (c.get("source") or "", c.get("season") or "")) for person, candidates in sorted(merged.items())}


def read_person_links(root: Any, source: str) -> Dict[str, str]:
    """``{external id: FEB person id}`` of the ``linked`` links of ``links/<source>.json`` at ``root`` (no file: nobody; a file that cannot be read raises, so a broken one is not published as 'no links')."""
    path = Path(root) / "links" / f"{source}.json"
    return linked_persons(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else {}
