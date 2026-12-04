"""Export of the rows of the local-first contract: one file per competition plus an index (#327, step 2).

A file holds what the season pipelines read, one row per team and game and (FEB) one per player and game; ``frontend/src/localdata`` sums
them on the device. Files carry no timestamp and are sorted by game, team and player, so a refresh that brings no new game changes no byte.
FBCYL's player rows (#644) come out with the identity resolved over the whole season (``fbcyl_player_rows``).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import quote

from src.local_data.publication import write_if_changed
from src.local_data.payload_format import FORMAT  # noqa: F401  (re-exported: the exporters and the tests import it from here)
from src.database.aggregation import AggregationPipelineBuilder
from src.database.aggregation.fbcyl_per_game_pipeline import build_fbcyl_season_rows_pipeline
from src.database.aggregation.fbcyl_player_rows import build_fbcyl_season_player_rows_pipeline
from src.utils.collection_utils import is_fbcyl, source_of

INDEX = "index.json"


def _order(row: Dict) -> tuple:
    return tuple(str(row.get(k, "")) for k in ("match_id", "team_id", "player_id"))


def _rows(collection: Any, pipeline: List[Dict]) -> List[Dict]:
    """The rows of a pipeline in a fixed order: Mongo returns the games as they were stored (the scraper's order, the archive's ``_id`` order),
    and the file must not depend on it."""
    return sorted(({k: v for k, v in row.items() if k != "_id"} for row in collection.aggregate(pipeline, allowDiskUse=True)), key=_order)


def normalised_name(name: Optional[str]) -> Optional[str]:
    """FBCYL's player key when there is no uuid: initial + the last two words (``$split`` on single spaces; a negative index counts from the end), the one rule (#1163)."""
    from src.utils.player_key import fbcyl_player_key

    return fbcyl_player_key(name)


def in_out_balance(diffs: List[Optional[int]]) -> int:
    """The plus-minus of a player from the ``pointDiff`` of his ``inOutsList`` (IN, OUT, IN, OUT...): the sum of OUT minus IN of every full pair.
    A missing ``pointDiff`` makes the pipeline's ``$reduce`` null and the game adds nothing, so it is 0 here."""
    total = 0
    for k in range(len(diffs) // 2):
        low, high = diffs[2 * k], diffs[2 * k + 1]
        if low is None or high is None:
            return 0
        total += high - low
    return total


def fbcyl_player_rows(collection: Any, played_only: bool = True) -> List[Dict]:
    """The FBCYL player rows of the contract: ``player_uuid`` completed (the raw one, else the one the same player has in another game of the
    season, else his normalised name), the plus-minus as ``pllss`` and no pipeline leftovers; sorted like the rest of the rows."""
    rows = _rows(collection, build_fbcyl_season_player_rows_pipeline(played_only))
    for row in rows:                                                  # Mongo leaves a field that is missing out of a ``$project``: these are None
        for field in ("uuid", "player_id", "player_name"):
            row.setdefault(field, None)
    known: Dict[Any, Any] = {}
    for row in rows:
        key = (row["team_id"], normalised_name(row["player_name"]))
        if row["uuid"] is not None and (key not in known or row["uuid"] > known[key]):
            known[key] = row["uuid"]                                  # $max of the uuids that are there, as the pipeline's
    for row in rows:
        key = (row["team_id"], normalised_name(row["player_name"]))
        row["player_uuid"] = row["uuid"] if row["uuid"] is not None else known.get(key, key[1])
        row["pllss"] = in_out_balance(row.pop("in_out_diffs"))
        del row["uuid"]
    return sorted(rows, key=lambda r: (str(r["match_id"]), str(r["team_id"]), str(r["player_uuid"]), str(r["player_name"])))


def _outside_division_one(collection: Any, name: str) -> set:
    """``{(game, is_local)}`` of the teams a game of an external source says are NOT Division I (#1061: NCAA keeps the game complete, with a visitor that is not Division I and its box, and what is
    published leaves that team out). Only ``division1: false`` counts: a source that says nothing of it (FIBA, ACB) keeps every team."""
    if not source_of(name):
        return set()
    outside = set()
    for doc in collection.find({}, {"HEADER.TEAM.division1": 1}):
        for position, team in enumerate(((doc.get("HEADER") or {}).get("TEAM") or [])[:2]):
            if team.get("division1") is False:
                outside.add((doc["_id"], position == 0))              # the first team is the local one
    return outside


def _scaled(value: Optional[float], factor: float) -> Optional[float]:
    return None if value is None else value * factor


def normalise_team_row(row: Dict[str, Any], league: str) -> Dict[str, Any]:
    """What a reader of a team row needs to know without telling the leagues apart (#1164): its ``league``, the real possessions and the possessions per 40 minutes of both sides,
    and the total rebounds of both sides. FEB's ``possessions`` are per 40 minutes (its rows are scaled by ``game_minutes``); FBCYL's are the real count. The products are the
    readers' own, in their order (``aggregateTeams.ts``: ``stored * (minutes / 40)`` and ``stored * (40 / minutes)``), so no figure changes a digit. ``possessions`` stays as it was."""
    minutes = row.get("game_minutes") or 40
    fbcyl = league == "fbcyl"
    out = {**row, "league": league}
    for side, prefix in (("possessions", ""), ("opponent_possessions", "opponent_")):
        stored = row.get(side)
        out[f"{prefix}real_possessions"] = stored if fbcyl else _scaled(stored, minutes / 40)
        out[f"{prefix}possessions_per_40"] = _scaled(stored, 40 / minutes) if fbcyl else stored
    if not fbcyl:                                                     # FBCYL reports its own total (its box counts what the two kinds may not add up to)
        out["total_rebounds"] = row["def_rebounds"] + row["off_rebounds"]
        out["opponent_total_rebounds"] = row["opponent_def_rebounds"] + row["opponent_off_rebounds"]
    return out


def export_collection(collection: Any, name: str, played_only: bool = True) -> Dict[str, Any]:
    """The payload of one competition: its team rows, its player rows (FEB; ``None`` for FBCYL) and how many games they come from. ``played_only=False`` keeps the players with no minutes (Talent counts the
    games without minutes, #1182); the web never asks for them."""
    fbcyl = is_fbcyl(name)
    team_rows = _rows(collection, build_fbcyl_season_rows_pipeline() if fbcyl else AggregationPipelineBuilder.build_season_rows_pipeline())
    player_rows = fbcyl_player_rows(collection, played_only) if fbcyl else _rows(collection, AggregationPipelineBuilder.build_season_player_rows_pipeline(played_only))
    outside = _outside_division_one(collection, name)
    if outside:
        team_rows = [r for r in team_rows if (r["match_id"], r["is_local"]) not in outside]
        player_rows = [r for r in player_rows if (r["match_id"], r["is_local"]) not in outside]
    league = source_of(name) or ("fbcyl" if fbcyl else "feb")
    return {"format": FORMAT, "collection": name, "league": league, "games": len({r["match_id"] for r in team_rows}),
            "team_rows": [normalise_team_row(r, league) for r in team_rows], "player_rows": player_rows}


def export_derived(collection: Any, name: str) -> Dict[str, Any]:
    """The ``DERIVED`` of every game of a competition that has it (#676): one row per game with its version, the names of the two teams (the pipelines read them from
    the header) and the two entries of ``DERIVED.TEAM`` in their order. The pbp tables of the web sum them per team; the rest of a game document is not needed."""
    fbcyl = is_fbcyl(name)
    rows, without = [], []
    for doc in collection.find({}, {"DERIVED": 1, "HEADER.TEAM.name": 1, "stats.teams.name": 1}):
        names = [t.get("name") for t in (doc.get("stats", {}).get("teams") if fbcyl else doc.get("HEADER", {}).get("TEAM")) or []]
        if "DERIVED" in doc:
            rows.append({"match_id": doc["_id"], "v": doc["DERIVED"].get("v"), "names": names, "teams": doc["DERIVED"].get("TEAM", [])})
        else:
            without.append((doc["_id"], {"code": str(doc["_id"]), "teams": [n for n in names if n]}))       # the coverage lists them (#630)
    rows.sort(key=lambda r: str(r["match_id"]))
    without = [entry for _id, entry in sorted(without, key=lambda pair: (isinstance(pair[0], str), pair[0]))]       # as Mongo sorts ``_id`` (numbers first)
    return {"format": FORMAT, "collection": name, "league": "fbcyl" if fbcyl else "feb", "games": len(rows), "total": len(rows) + len(without), "without_derived": without,
            "rows": rows}


def file_name(name: str) -> str:
    """An ASCII file name for a collection (names have accents, ``ª`` and ``º``): the percent-encoding with ``~`` for ``%`` (names have ``_``, not ``~``)."""
    return quote(name, safe="").replace("%", "~") + ".json"


def _dump(payload: Dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str) + "\n").encode("utf-8")


def _games_collections(db: Any) -> List[str]:
    from src.services.derived_backfill import fbcyl_collection_names, feb_collection_names

    return sorted(set(feb_collection_names(db)) | set(fbcyl_collection_names(db)))


def export_all(db: Any, out_dir: Path, only: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Write the file of every games collection (or of ``only``, keeping the rest of the directory) and the index; returns the index.

    Without ``only`` the directory mirrors the database: files of competitions that no longer exist are removed.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = list(only) if only is not None else _games_collections(db)
    previous = {}
    if only is not None and (out_dir / INDEX).is_file():
        previous = {c["name"]: c for c in json.loads((out_dir / INDEX).read_text(encoding="utf-8"))["collections"]}
    entries = dict(previous)
    for name in wanted:
        payload = export_collection(db[name], name)
        data = _dump(payload)
        write_if_changed(out_dir / file_name(name), data)
        entries[name] = {"name": name, "file": file_name(name), "league": payload["league"], "games": payload["games"], "bytes": len(data)}
    index = {"format": FORMAT, "collections": [entries[n] for n in sorted(entries)]}
    if only is None:
        keep = {e["file"] for e in index["collections"]} | {INDEX}
        for stale in out_dir.glob("*.json"):
            if stale.name not in keep:
                stale.unlink()
    write_if_changed(out_dir / INDEX, _dump(index))
    return index
