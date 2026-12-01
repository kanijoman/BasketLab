"""The images of the external teams for the individual scouting (#1101, point 4; decisions of 01/12/2026): ``web-data-ext`` publishes them as ``web-data`` does for FEB (``images_export``,
``mode: images``) with an ``ExternalSource`` in place of the FEB:

* the bio of a player is the one of the most recent source: his own games (FIBA, ACB and EuroLeague write birth and height; NCAA none) and, when he is linked to a FEB person
  (``identity_link.link_players``, in memory, as ``person_bio`` does), that person's FEB rosters and other linked players; the height is the HIGHEST of all, the date of birth never changes;
* the photo is the one of the linked FEB person (``imagenes.feb.es/foto.aspx?c=<id>``, what FEB games write): no external source keeps one yet (#1232);
* there is no crest (the external games have no URL of it) and no «Trayectoria» (alta and baja are FEB's).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.local_data.images_export import Source
from src.market.external_bio import external_bio, read_games
from src.market.identity_link import external_players, link_players
from src.market.person_bio import LINKED_SOURCES, person_candidates
from src.market.roster_store import read_rosters

FEB_PHOTO = "https://imagenes.feb.es/foto.aspx?c={pid}"
OWN_BIO_SOURCES = ("fiba", "acb", "euroleague")          # the external sources whose games say the birth and the height of a player


class NoDownload:
    """No image is downloaded: what a publication without network (the tests, the vectors) uses; ``run_web_data_ext.py`` passes the real ``Source``."""

    def get(self, url: str) -> None:
        return None

    def length(self, url: str) -> None:
        return None


class ExternalSource(Source):
    """What the publication knows of the external players: their own bio (``own``, by player id), the FEB person each one is linked to (``persons``) and the bio of every source of those
    persons (``bio``). ``fetch`` downloads the images (a ``Source``: the network; ``NoDownload`` by default)."""

    def __init__(self, own: Dict[str, List[Dict[str, Any]]], persons: Dict[str, str], bio: Dict[str, List[Dict[str, Any]]], fetch: Optional[Any] = None) -> None:
        super().__init__()
        self.own, self.persons, self.people, self.fetch = own, persons, bio, fetch or NoDownload()

    def get(self, url: str) -> Optional[bytes]:
        return self.fetch.get(url)

    def length(self, url: str) -> Optional[int]:
        return self.fetch.length(url)

    def identity(self, team_id: str, player_id: str) -> Tuple[Optional[str], Optional[str]]:
        return None, None                                     # no page to read: the bio comes from the sources (``candidates``)

    def trajectory(self, team_id: str, player_id: str) -> None:
        return None

    def candidates(self, player_id: str) -> List[Dict[str, Any]]:
        person = self.persons.get(player_id)
        return [*self.own.get(player_id, []), *(self.people.get(person, []) if person else [])]

    def linked_photo(self, player_id: str) -> Optional[str]:
        person = self.persons.get(player_id)
        return FEB_PHOTO.format(pid=person.split(":", 1)[1]) if person and person.startswith("feb:") else None

    def default_logo(self, team_id: str) -> Optional[str]:
        return None


def external_source(root: Any, fetch: Optional[Any] = None) -> ExternalSource:
    """The ``ExternalSource`` of the external archive at ``root`` (its games, ``rosters/``): the links of FIBA and ACB to FEB persons and the bio of every source."""
    root = Path(root)
    rosters = read_rosters(root / "rosters") if (root / "rosters").is_dir() else []
    own: Dict[str, List[Dict[str, Any]]] = {}
    persons: Dict[str, str] = {}
    for source in OWN_BIO_SOURCES:
        if not (root / source).is_dir():
            continue
        games = list(read_games(root / source))
        everyone = {str(p["id"]): str(p["id"]) for g in games for t in (g.get("BOXSCORE") or {}).get("TEAM") or [] for p in t.get("PLAYER") or [] if p.get("id")}
        own.update(external_bio(games, everyone, source))
        if source in LINKED_SOURCES and rosters:
            persons.update({str(l["external"]): str(l["feb"]) for l in link_players(rosters, external_players(games)) if l.get("status") == "linked" and l.get("feb")})
    return ExternalSource(own, persons, person_candidates(root), fetch)
