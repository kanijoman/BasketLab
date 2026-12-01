"""The bio of a FEB person from every source, for the individual scouting (#1101, point 4; decisions of 01/12/2026): the height is the HIGHEST any source says (it never decreases: FEB repeats
one height in every season for 78 % of the players linked to FIBA) and the date of birth never changes (the one of the FEB page stays; the sources fill it when the page does not say it).

``person_candidates`` reads the external archive the publications download (``rosters/<season>.json`` and the games of FIBA and ACB) and links its players to FEB persons IN MEMORY, as
``run_identity_links`` does (``identity_link.link_players``: the same date of birth and name), so no links file has to travel between workflows.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.market.bio import normalize_height
from src.market.external_bio import external_bio, linked_persons, read_games
from src.market.identity_link import external_players, link_players
from src.market.roster_store import read_rosters

LINKED_SOURCES = ("fiba", "acb")        # the external sources whose players carry a bio and are linked to FEB persons


def person_candidates(root: Any, sources: Iterable[str] = LINKED_SOURCES) -> Dict[str, List[Dict[str, Any]]]:
    """``{FEB person id: [{source, season, birth, height, ...}]}``: the FEB rosters of every season and the players of ``sources`` linked to the person (only ``linked`` links)."""
    root = Path(root)
    rosters = read_rosters(root / "rosters") if (root / "rosters").is_dir() else []
    out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rosters:
        out[str(row["person_id"])].append({"source": "feb", "season": str(row.get("season")), "birth": row.get("birth"), "height": row.get("height")})
    for source in sources:
        if not (root / source).is_dir():
            continue
        games = list(read_games(root / source))
        links = {"links": link_players(rosters, external_players(games))}
        for person, candidates in external_bio(games, linked_persons(links), source).items():
            out[person].extend(candidates)
    return dict(out)


def _iso_to_page(birth: Any) -> Optional[str]:
    try:
        return date.fromisoformat(str(birth)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return None


def scouting_identity(identity: Tuple[Optional[str], Optional[str]], candidates: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[str]]:
    """``(birth dd/mm/yyyy, height "NNN cm")`` of a player of the scouting: the page's birth (else the most recent source that says it) and the highest height of the page and the sources."""
    birth, height = identity
    if birth is None:
        dated = sorted((c for c in candidates if c.get("birth")), key=lambda c: str(c.get("season") or ""), reverse=True)
        birth = next((b for b in (_iso_to_page(c["birth"]) for c in dated) if b), None)
    heights = [h for h in [normalize_height(height), *(normalize_height(c.get("height")) for c in candidates)] if h]
    return birth, (f"{max(heights)} cm" if heights else height)
