"""The links of each person of FEB (#1413): who the publication says she is in the other sources and under which other ids of FEB, by which rule and with what in common, so that the staff can see in her profile that one
of them is somebody else and say so (``decisions/links.json``). ``talent-data`` publishes it as ``links``, apart from ``identities``, which every profile opens: only the administrator of the project reads this one.

Pure functions over the documents ``links/<source>.json`` (``review_queue.read_review_links``) and the published rows with their season and competition (``publish``).
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from src.market.review_queue import SOURCES, people_of, player_of

FORMAT = 1


def person_links(links: Mapping[str, Mapping[str, Any]], rows: Iterable[Mapping[str, Any]], persons: Set[str]) -> Optional[Dict[str, Any]]:
    """``{format, persons: {FEB person: [link]}}`` of the ``persons`` with a profile: each link has the player as the queue shows him (``player_of``), its ``source`` and what the rule saw in common (``shared``), in the
    order of ``SOURCES`` and of the ids. The rows of a person are all under the id that stays (#1407), so where another id of FEB was comes from its link (``teams``). ``None`` when nobody is linked."""
    linked = [(source, link) for source in SOURCES for link in (links.get(source) or {}).get("links") or [] if link.get("status") == "linked" and link["feb"] in persons]
    if not linked:
        return None
    teams = [{"person_id": link["external"], "season": season, "team_id": team} for _, link in linked for season, team in link.get("teams") or []]
    people = people_of(rows, teams, {str(link["external"]) for _, link in linked})
    found: Dict[str, List[Dict[str, Any]]] = {}
    for source, link in sorted(linked, key=lambda pair: (SOURCES.index(pair[0]), str(pair[1]["external"]))):
        found.setdefault(str(link["feb"]), []).append({"source": source, **player_of(link, people), "shared": list(link.get("shared") or [])})
    return {"format": FORMAT, "persons": found}
