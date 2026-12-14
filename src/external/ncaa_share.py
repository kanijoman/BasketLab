"""A game between two conferences belongs to the competition of EACH of them (#1354, replaces the single owner of 23/11/2026): the conference of the visitor must show the games its team played away from
home against other conferences. The game is asked for ONCE and stored by its owner (``NcaaSource.owner``: the conference of the home team, the visitor's when the home team is not Division I) and copied, with
no request, to the competition of the other conference of the same sex and season. It also fills the games stored before. The document is the same in both (the competition name of the catalogue is the
sex's, not the conference's). The owner is the original: a copy follows it when the owner rewrites the game (a correction, a new reliability verdict), and is never the source of another."""
from __future__ import annotations

from typing import Any, Dict, Optional


def _owner(doc: Dict[str, Any]) -> Optional[str]:
    teams = (doc.get("HEADER") or {}).get("TEAM") or []                  # the home team first
    return next((str(t["conference_id"]) for t in teams if t.get("conference_id") is not None), None)


def share_between_conferences(db: Any, collections: Dict[str, Dict[str, Any]]) -> int:
    """Copies (or refreshes) the games of every competition in the competitions of the other conferences of their teams; returns how many were written."""
    by_key = {(e["gender"], str(e["season_value"]), str(e["ncaa"]["conference_id"])): name for name, e in collections.items() if (e.get("ncaa") or {}).get("conference_id")}
    written = 0
    for name, entry in collections.items():
        targets: Dict[str, set] = {}
        for doc in db[name].find({}, {"HEADER.TEAM.conference_id": 1}):
            if _owner(doc) != str((entry.get("ncaa") or {}).get("conference_id")):
                continue                                                  # a copy is not the original
            for team in (doc.get("HEADER") or {}).get("TEAM") or []:
                conference = team.get("conference_id")
                target = by_key.get((entry["gender"], str(entry["season_value"]), str(conference))) if conference is not None else None
                if target and target != name:
                    targets.setdefault(target, set()).add(doc["_id"])
        for target, ids in targets.items():
            for game_id in sorted(ids):
                original = db[name].find_one({"_id": game_id})
                if db[target].find_one({"_id": game_id}) != original:
                    db[target].replace_one({"_id": game_id}, original, upsert=True)
                    written += 1
    return written
