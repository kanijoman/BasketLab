"""The photo of a player of an external source (#1232; decision of 01/12/2026: the bio, photo included, is the one of the most recent source).

Measured on 04/12/2026: ESPN (NCAA) and FIBA keep the photos in their CDN by the id of the player, so the URL comes from the id (the games already archived have it too, with no request; a player
with no photo answers 404); ACB and the EuroLeague give its URL in what their converters read, which keep it in the player of the game (``logo``, as FEB does).
"""
from __future__ import annotations

from typing import Optional

ESPN = "https://a.espncdn.com/i/headshots/{league}-college-basketball/players/full/{id}.png"
FIBA = "https://assets.fiba.basketball/image/upload/h_400/f_jpg/q_auto/.headshot--person_{id}"          # a JPEG 400 px high: ``images_export.reduce_photo`` takes it to 200


def own_photo(league: str, gender: str, player_id: str, game_photo: Optional[str] = None) -> Optional[str]:
    """The URL of the photo of ``player_id`` (``<source>:<id>``) in his own source: the one his game says (ACB, EuroLeague) or, for NCAA and FIBA, the one of its CDN by his id; ``None`` when there is none."""
    if game_photo:
        return game_photo
    key = player_id.split(":", 1)[-1]
    if league == "ncaa":
        return ESPN.format(league="mens" if gender == "M" else "womens", id=key)
    if league == "fiba":
        return FIBA.format(id=key)
    return None
