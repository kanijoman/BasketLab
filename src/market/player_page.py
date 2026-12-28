"""The page of a player of FEB (#1412): who he is, also when he is on no roster any more.

The roster of a team (``live_prep.roster_fetcher``) only lists who is still in it, so who left in the middle of a season, or before the first sweep, had no full name, birth or nationality.
``https://baloncestoenvivo.feb.es/jugador/<team id>/<player id>`` says them, each in a ``.nodo`` with its label, and the row that comes out is the one a roster would have. Position and height are nearly always
empty. Two answers are not a row and not a failure either: ``GONE``, a 404, is an id FEB retired, the usual end of a duplicate it joined to another id (with whatever team); ``BLANK`` is the page of the player in a team that
gave him up, with the team and its season and nothing of him, and with another of his teams he may be there. The page has no contract: what is not the page of a player is unknown, never a guess.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Optional, Union

from bs4 import BeautifulSoup

from src.live_prep.roster_fetcher import TIMEOUT_S, _HEADERS, _birth, _clean, _field, _number

logger = logging.getLogger(__name__)

PLAYER_URL = "https://baloncestoenvivo.feb.es/jugador/{team_id}/{player_id}"
GONE, BLANK = "gone", "blank"

Row = Dict[str, Any]


def _given_name_first(written: str) -> str:
    """``PRUEBA UNO, ANA`` -> ``ANA PRUEBA UNO``, as the rosters write it."""
    surnames, _, given = written.partition(",")
    return " ".join(f"{given} {surnames}".split())


def parse_player(html: Union[str, bytes], team_id: Any) -> Union[Row, str, None]:
    """The row of the player (``roster_fetcher.parse_roster``), ``BLANK`` when his page says nothing of him, or None when it is not the page of a player. It does not say his formation, and the shirt he wore is in the
    boxes."""
    soup = BeautifulSoup(html, "html.parser") if html else None
    written = soup.select_one(".jugador .nombre") if soup else None
    if written is None:
        return None
    name = _given_name_first(written.get_text())
    if not name:
        return BLANK
    said: Dict[Optional[str], Optional[str]] = {}
    for node in soup.select(".nodo"):
        label, value = node.select_one(".label"), node.select_one(".string")
        if label and value:
            said.setdefault(_field([label.get_text()]), _clean(value.get_text()))
    return {"team_id": str(team_id), "name": name, "formacion": None, "birth": _birth(said.get("nacimiento")), "nationality": said.get("nacionalidad"), "position": said.get("puesto"), "dorsal": None,
            "height": _number(said.get("altura"))}


def fetch_player(team_id: Any, player_id: Any, get: Optional[Callable[..., Any]] = None, timeout: float = TIMEOUT_S) -> Union[Row, str, None]:
    """The row of a player, ``GONE`` when FEB has no page for the id, ``BLANK`` when the one of this team says nothing of him, or None when it cannot be known (network, HTTP error, another page)."""
    if get is None:
        import requests

        get = requests.get
    try:
        response = get(PLAYER_URL.format(team_id=team_id, player_id=player_id), headers=_HEADERS, timeout=timeout)
        if response.status_code == 404:
            return GONE
        response.raise_for_status()
        return parse_player(response.content, team_id)
    except Exception as exc:  # noqa: BLE001 - FEB is down or changed: it is asked again another day
        logger.warning("Page of a player of team %s not available: %s %s", team_id, type(exc).__name__, getattr(getattr(exc, "response", None), "status_code", ""))       # a public log: the message has the address
        return None
