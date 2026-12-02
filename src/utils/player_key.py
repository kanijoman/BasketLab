"""The key of a FBCYL player without uuid (#1163): ONE rule for the published rows (the ``$split`` of ``fbcyl_pipeline``, ``local_data.export.normalised_name``) and for IN/OUT
(``_inout_game_lookup``), which had one of its own and never found a player with a name of two words.

The initial of the first word and the last two words, split on single spaces as Mongo's ``$split`` does: «ANA MARIA PEREZ LOPEZ» -> «A PEREZ LOPEZ», «ANA PEREZ» -> «A ANA PEREZ»
(the second from the end of two words is the first), «ANA» -> «A ANA ANA».
"""
from __future__ import annotations

from typing import Optional


def fbcyl_player_key(name: Optional[str]) -> Optional[str]:
    if name is None:
        return None
    words = name.split(" ")
    return f"{words[0][:1]} {words[len(words) - 2]} {words[-1]}"
