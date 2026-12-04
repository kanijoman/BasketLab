"""What the federations answer about the images of a team (#717, #721), split from ``images_export`` (#1135): the bytes of an image, the size it announces, the identity and the
«Trayectoria» of a FEB player and, for FBCYL, where the ESB says the crest and the photo are.

A server that answers errors ``BREAK_AFTER`` times in a row is not asked again in the run (#1135: Tercera FEB answered 500 to every image and each group spent a minute asking for nothing);
the images it had are kept (``images_export._image``).
"""
from __future__ import annotations

import base64
import json
from typing import Any, Dict, List, Optional, Tuple

BREAK_AFTER = 10             # errors in a row from one server after which it is not asked again in the run (#1135: Tercera FEB answered 500 to every image, 57-91 s per group)
TEAM_LOGO = "https://imagenes.feb.es/imagen.aspx?i={tid}&ti=1"
FBCYL_ESB = "https://esb.optimalwayconsulting.com/fbcyl/1/jR4rgA5K6Chhh5vyfrxo9wTScdg2NT7K"


class Source:
    """What the FEB answers: the bytes of an image, the size it announces, and the identity of a player. Replaced by a fake in the tests. ``bio`` are the candidates of every source of each FEB
    person (``market.person_bio.person_candidates``, #1101): the height of the scouting is the highest of all of them and the page (decision of 01/12/2026)."""

    def __init__(self, bio: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> None:
        self.bio = bio or {}

    def _errors(self) -> Tuple[Dict[str, int], Any]:
        """The errors in a row of each server and their lock (made on first use: a subclass of the tests may not call ``__init__``)."""
        if not hasattr(self, "_in_a_row"):
            import threading

            self._in_a_row, self._lock = {}, threading.Lock()
        return self._in_a_row, self._lock

    def _ask(self, method: str, url: str) -> Any:
        """The answer of the server, or ``None``: when it fails, and without asking when its last ``BREAK_AFTER`` answers were errors of the server (5xx, or none at all; #1135). Any
        answer of the server (a 404 of a missing image too) starts the count again."""
        import requests
        from urllib.parse import urlsplit

        host = urlsplit(url).netloc
        errors, lock = self._errors()
        with lock:
            if errors.get(host, 0) >= BREAK_AFTER:
                return None
        try:
            response = getattr(requests, method)(url, timeout=10, **({"allow_redirects": True} if method == "head" else {}))
        except Exception:  # noqa: BLE001 - no answer: an error of the server; the image is left out (or kept), not a failure of the publication
            response = None
        with lock:
            errors[host] = errors.get(host, 0) + 1 if response is None or response.status_code >= 500 else 0
        return response if response is not None and response.status_code < 400 else None

    def candidates(self, player_id: str) -> List[Dict[str, Any]]:
        """What every source says of the FEB person of ``player_id`` (``bio``); a subclass of the tests may not call ``__init__``."""
        return (getattr(self, "bio", None) or {}).get(f"feb:{player_id}", [])

    def photo_urls(self, collection: str, player_id: str, game_photo: Optional[str]) -> List[str]:
        """The URLs of the photo of a player, the preferred first: the next one is tried when one cannot be had (#1232). FEB: the one its games say; the external sources, the one of the most
        recent source (``ExternalSource``)."""
        return [game_photo] if game_photo else []

    def default_logo(self, team_id: str) -> Optional[str]:
        """The crest of a team whose games say none: the FEB's by its id (an external team has none)."""
        return TEAM_LOGO.format(tid=team_id)

    def get(self, url: str) -> Optional[bytes]:
        response = self._ask("get", url)
        return response.content if response is not None else None

    def length(self, url: str) -> Optional[int]:
        response = self._ask("head", url)
        try:
            return int(response.headers["content-length"]) if response is not None else None
        except (KeyError, TypeError, ValueError):
            return None

    def identity(self, team_id: str, player_id: str) -> Tuple[Optional[str], Optional[str]]:
        """``(birth date dd/mm/yyyy, height "NNN cm")`` as the server scraped them from the FEB's player page (``PlayerDataFetcher``)."""
        from src.services.player_data_fetcher import PlayerDataFetcher

        birth, _age, height = PlayerDataFetcher(None, "").get_player_birth_info(player_id, team_id)
        return birth, height

    def trajectory(self, team_id: str, player_id: str) -> Optional[List[Dict[str, Optional[str]]]]:
        """The lines of the «Trayectoria» of the player page (``feb_trajectory``), or ``None`` when the page cannot be had or read: a player is never hidden for not knowing (#1082)."""
        from src.local_data.feb_trajectory import fetch_trajectory

        return fetch_trajectory(team_id, player_id)

    def _esb(self, path: str) -> Any:
        import requests

        try:
            response = requests.get(f"{FBCYL_ESB}{path}", timeout=10)
            response.raise_for_status()
            return json.loads(base64.b64decode(response.text)).get("messageData")
        except Exception:  # noqa: BLE001 - an answer that cannot be had is a blank, not a failure of the publication
            return None

    def photo_url(self, uuid: str) -> Optional[str]:
        """FBCYL: the URL of the photo a player (by uuid) has now, or ``None``."""
        found = self._esb(f"/Federateds/getPhotobyUuidFederat/{uuid}")
        return (found[0].get("photoUrl") or None) if isinstance(found, list) and found else None

    def team_logo_url(self, team_id: str) -> Optional[str]:
        """FBCYL: the URL of the crest of a team (by ``teamIdExtern``), or ``None``."""
        found = self._esb(f"/Clubs/getImageByTeamId/{team_id}")
        return found if isinstance(found, str) and found.startswith("http") else None
