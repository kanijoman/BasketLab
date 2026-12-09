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


# --- #1299: who usually starts goes into the package, FEB and FBCYL ---------------------------------------------------------------------

def test_the_package_counts_the_games_each_player_started_fbcyl():
    stored, _ = _stored_game()
    acc = SeasonAccumulator()
    acc.add_game(FBCYL.adapt(stored))
    for tid, table in acc.players.items():
        started = [pid for pid, p in table.items() if p.starts]
        assert len(started) == 5, tid
    package = acc.to_package("C", "2026", *acc.players, None, None)
    assert sum(1 for p in package.tables["players"].values() if p.get("starts")) == 5


def test_the_starts_are_added_game_after_game_feb():
    from src.live_core.recorded_feed import RecordedFeed

    feed = RecordedFeed.load(Path(__file__).parent / "recordings" / "2536133.rec.json.gz")
    final = feed.document_at(feed.duration)
    acc = SeasonAccumulator()
    acc.add_game(final)
    acc.add_game(final)
    for table in acc.players.values():
        assert sorted(p.starts for p in table.values() if p.starts) == [2] * 5


def test_a_live_session_shows_the_usual_five_when_the_feed_writes_no_entries_regression():
    """#1299, Universidad de León - Babieca: no "enters the court" lines at the tip-off, so nobody was on court until their first action."""
    from src.live_core.session import LiveSession

    stored, _ = _stored_game()
    doc = FBCYL.adapt(stored)
    acc = SeasonAccumulator()
    acc.add_game(doc)
    own, rival = list(acc.players)
    session = LiveSession(acc.to_package("C", "2026", own, rival, None, None).dumps())
    lines = [dict(line) for line in doc["PLAYBYPLAY"]["LINES"] if not (line["action"] == "subst" and line["time"] == "10:00" and line["quarter"] == "1")]
    early = {**doc, "PLAYBYPLAY": {"LINES": [line for line in lines if int(line["num"]) < 20]}}      # the first minutes, without the entries
    snapshot = session.update(early)["snapshot"]
    for team in (own, rival):
        on = [p for p in snapshot["players"].values() if str(p["team_id"]) == team and p["on_court"]]
        assert len(on) == 5, team
        assert sum(1 for p in on if p.get("forecast")) >= 1


def test_the_official_starters_of_a_feb_box_survive_the_projection_regression():
    """Review of #1303: ``FEB_PROJECTION`` dropped ``inn``, so the official flags were lost and the five was guessed from the moves."""
    from src.live_core.recorded_feed import RecordedFeed
    from src.live_prep.game_sources import FEB_PROJECTION
    from src.pbp.game_possessions import game_events
    from src.pbp.onoff_stats import tip_off_starters

    feed = RecordedFeed.load(Path(__file__).parent / "recordings" / "2536133.rec.json.gz")
    final = feed.document_at(feed.duration)
    events = game_events(final, False)
    natural = tip_off_starters(final, events, False)             # who the moves say (the box has no flag in a live recording)
    played = {str(e.player_id) for e in events if e.player_id}
    flagged = set()
    for team in final["BOXSCORE"]["TEAM"]:
        mine = {str(p["id"]) for p in team["PLAYER"]}
        kept = sorted(pid for pid in natural if pid in mine)[:4]
        other = sorted(pid for pid in played & mine if pid not in natural)[0]      # a bench player the official box calls a starter
        flagged |= set(kept) | {other}
        for p in team["PLAYER"]:
            p["inn"] = "1" if str(p["id"]) in set(kept) | {other} else "0"
    acc = SeasonAccumulator()
    acc.add_game(_project(final, list(FEB_PROJECTION)))
    assert {pid for table in acc.players.values() for pid, p in table.items() if p.starts} == flagged
