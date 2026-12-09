"""#1302: the package of an FBCYL match carries the usual pace of each team.

Bug: the FBCYL games are read from Mongo with a projection and the adapted FEB document has no box totals, so ``game_pace`` gave 0.0 for every
game and the package had a pace of 0 (or none) for FBCYL teams.
"""
import gzip
import json
from pathlib import Path
from typing import Any, Dict

from src.live_prep.game_sources import FBCYL, FBCYL_PROJECTION
from src.live_prep.package_builder import SeasonAccumulator
from src.pbp.game_possessions import game_pace

FIXTURE = Path(__file__).parent / "fixtures" / "fbcyl_game_ok.json.gz"


def _project(node: Any, paths: list) -> Any:
    """What Mongo hands back for a projection of dotted paths (lists are walked)."""
    if isinstance(node, list):
        return [_project(item, paths) for item in node]
    if not isinstance(node, dict):
        return node
    out: Dict[str, Any] = {}
    for head in {p.split(".", 1)[0] for p in paths}:
        if head not in node:
            continue
        rest = [p.split(".", 1)[1] for p in paths if p.split(".", 1)[0] == head and "." in p]
        out[head] = _project(node[head], rest) if rest else node[head]
    return out


def _stored_game() -> Dict[str, Any]:
    full = json.load(gzip.open(FIXTURE, "rt", encoding="utf-8"))
    return {"_id": "x", **_project(full, list(FBCYL_PROJECTION))}, full


def test_an_fbcyl_game_read_with_the_projection_has_the_pace_of_the_whole_document():
    stored, full = _stored_game()
    assert game_pace(full) > 50
    adapted = FBCYL.adapt(stored)
    acc = SeasonAccumulator()
    acc.add_game(adapted)
    assert len(acc.pace_log) == 1
    assert acc.pace_log[0][1] == game_pace(full)


def test_a_game_whose_pace_cannot_be_read_is_not_a_pace_of_zero():
    stored, _ = _stored_game()
    stored["stats"]["teams"][0].pop("data", None)
    stored["stats"]["teams"][1].pop("data", None)
    acc = SeasonAccumulator()
    acc.add_game(FBCYL.adapt(stored))
    assert acc.pace_log == []
