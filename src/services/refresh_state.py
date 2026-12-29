"""What the refresh remembers between runs (#924): which collections are CLOSED and which matches keep failing.

A refresh used to check EVERY active collection EVERY time (about 27 requests and 2.5 MB each, ~3.7 s from the runner) even when nothing could have changed, and to ask again for a match
that fails on every run. Thresholds (the user's, 13/11/2026):

* a collection is CLOSED when its last game is more than ``CLOSED_AFTER_DAYS`` old and it was up to date at its last check; it is checked again every ``RECHECK_CLOSED_EVERY_DAYS``
  days, not on every run (the current season, and anything with a recent or missing game, is checked every time);
* a collection without ANY game has no last game to be old: it is closed the same way when its season is over and there is nothing left to ask (``nothing_left_to_ask``, #1392);
* a stored game of the last days (``recheck_days``) is downloaded again at most once per half-day slot (``slot_of``, 12 h: decision of 03/12/2026, #1145; before, on every refresh, a weekend game ~20
  times); the mark is the slot (``2026-10-29p``: a day and ``a``/``p``), so the archive changes twice a day at most;
* a match that fails is asked again until it has failed ``MAX_ATTEMPTS`` times over at least ``MIN_DAYS_BEFORE_UNAVAILABLE`` days; then it is «unavailable» and asked once every
  ``REVIEW_UNAVAILABLE_EVERY_DAYS`` days; if it ever arrives it is stored and forgotten here.

The state is ``{"checked": day, "last_game": day, "empty": true, "failed": {code: {n, first, last, why, unavailable}}}`` in the ``refresh`` field of ``COLLECTION_META``: it travels in the archive, so it is saved with
DAYS (never times: a time would change the archive on every refresh) and always in the same order. A network failure never closes a collection.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from src.utils.time_utils import season_start_year

META = "COLLECTION_META"
CLOSED_AFTER_DAYS = 14
RECHECK_CLOSED_EVERY_DAYS = 7
MAX_ATTEMPTS = 6
MIN_DAYS_BEFORE_UNAVAILABLE = 3
REVIEW_UNAVAILABLE_EVERY_DAYS = 30
MAX_OUTAGE_RUNS = 6                   # runs in a row in which FEB answered 5xx before the deferral becomes an error (about 3 days, as MIN_DAYS_BEFORE_UNAVAILABLE; #1146)
_WHY = 120
RECHECK_MARK_DAYS = 7                 # a mark older than this is of no use: the window of rechecks is of days (#1145)


def _day(value: Any) -> Optional[date]:
    """A day from ``2026-11-13`` or from an ISO datetime (``2026-11-13T14:00``), or None."""
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def is_closed(state: Optional[Dict[str, Any]], today: date) -> bool:
    """True when the last game is more than ``CLOSED_AFTER_DAYS`` old (or the collection is marked ``empty``) and the last check was less than ``RECHECK_CLOSED_EVERY_DAYS`` ago; without
    a last game or that mark, or without the day of the check, never."""
    state = state or {}
    last, checked = _day(state.get("last_game")), _day(state.get("checked"))
    if checked is None or (last is None and state.get("empty") is not True):
        return False
    return (last is None or (today - last).days > CLOSED_AFTER_DAYS) and 0 <= (today - checked).days < RECHECK_CLOSED_EVERY_DAYS


def nothing_left_to_ask(season: Any, job: Dict[str, Any], fresh: Dict[str, Any], today: date) -> bool:
    """#1392: a collection with no game stored, of a season that is over (September to August; one that cannot be read is not), whose calendar was read and lacks nothing and whose matches,
    if FEB lists any, are ALL unavailable: one that failed for now or is not finished can still arrive."""
    past = str(season).isdecimal() and int(season) < season_start_year(today)
    return past and fresh.get("up_to_date") is True and fresh.get("games_in_db") == 0 and job.get("total") == len(job.get("unavailable") or [])


def record_check(state: Dict[str, Any], up_to_date: Optional[bool], last_game: Any, today: date, empty: bool = False) -> Dict[str, Any]:
    """After a check: closes the collection if it is up to date and its last game is old, or if it is ``empty`` (``nothing_left_to_ask``); opens it otherwise. The failed matches are not
    touched."""
    day = _day(last_game)
    state.pop("empty", None)
    if up_to_date is True and day is not None and (today - day).days > CLOSED_AFTER_DAYS:
        state["checked"], state["last_game"] = today.isoformat(), day.isoformat()
        return state
    state.pop("checked", None)
    state.pop("last_game", None)
    if empty:
        state["checked"], state["empty"] = today.isoformat(), True
    return state


def slot_of(now: datetime) -> str:
    """The half-day slot of a moment (``2026-10-29a`` before noon, ``2026-10-29p`` from noon): a game is looked at again once per slot (#1145)."""
    return f"{now.date().isoformat()}{'a' if now.hour < 12 else 'p'}"


def needs_recheck(state: Optional[Dict[str, Any]], code: Any, now: datetime) -> bool:
    """False when the game was looked at again in the slot of ``now`` already."""
    return ((state or {}).get("rechecked") or {}).get(str(code)) != slot_of(now)


def record_recheck(state: Dict[str, Any], code: Any, now: datetime) -> Dict[str, Any]:
    """The game was downloaded again in this slot; the marks of more than ``RECHECK_MARK_DAYS`` days ago go."""
    marks = {c: m for c, m in (state.get("rechecked") or {}).items() if (_day(m) or now.date()) >= date.fromordinal(now.date().toordinal() - RECHECK_MARK_DAYS)}
    marks[str(code)] = slot_of(now)
    state["rechecked"] = marks
    return state


def should_ask(state: Optional[Dict[str, Any]], code: Any, today: date) -> bool:
    """False only for an unavailable match that was asked less than ``REVIEW_UNAVAILABLE_EVERY_DAYS`` ago."""
    entry = ((state or {}).get("failed") or {}).get(str(code))
    if not entry or not entry.get("unavailable"):
        return True
    last = _day(entry.get("last"))
    return last is None or (today - last).days >= REVIEW_UNAVAILABLE_EVERY_DAYS


def record_failure(state: Dict[str, Any], code: Any, why: str, today: date) -> Dict[str, Any]:
    """One more failed attempt for a match; it becomes unavailable after ``MAX_ATTEMPTS`` over ``MIN_DAYS_BEFORE_UNAVAILABLE`` days (and stays so, asked once a month)."""
    failed = state.setdefault("failed", {})
    entry = failed.get(str(code)) or {"n": 0, "first": today.isoformat()}
    entry["n"] = int(entry.get("n", 0)) + 1
    entry["last"] = today.isoformat()
    entry["why"] = str(why)[:_WHY]
    first = _day(entry.get("first")) or today
    entry["unavailable"] = bool(entry.get("unavailable")) or (entry["n"] >= MAX_ATTEMPTS and (today - first).days >= MIN_DAYS_BEFORE_UNAVAILABLE)
    if not entry["unavailable"]:
        entry.pop("unavailable")
    failed[str(code)] = entry
    return state


def record_success(state: Dict[str, Any], code: Any) -> Dict[str, Any]:
    """A match that arrived: no more memory of its failures."""
    failed = state.get("failed")
    if failed and str(code) in failed:
        del failed[str(code)]
        if not failed:
            del state["failed"]
    return state


def record_outage(state: Dict[str, Any], today: date) -> int:
    """FEB answered 5xx in this run (#1146): one more run in a row without being able to ask; returns how many (the days, never the times, as the rest of the state)."""
    down = dict(state.get("feb_down") or {})
    down["runs"] = int(down.get("runs") or 0) + 1
    down.setdefault("first", today.isoformat())
    down["last"] = today.isoformat()
    state["feb_down"] = down
    return down["runs"]


def clear_outage(state: Dict[str, Any]) -> Dict[str, Any]:
    """A run that could ask FEB: no more memory of the outage."""
    state.pop("feb_down", None)
    return state


def unavailable_codes(state: Optional[Dict[str, Any]]) -> List[str]:
    return sorted(c for c, e in ((state or {}).get("failed") or {}).items() if e.get("unavailable"))


def report_failure(job: Dict[str, Any], state: Optional[Dict[str, Any]], code: str, today: date, exc: Optional[Exception] = None) -> None:
    """A match that is not stored did not arrive (``exc`` is what its download raised; without it, there was no data): one more failure in ``state`` and, in ``job``, an error or, once it is
    unavailable, one more of the ones set aside. A monthly review that fails again is no news: told as an error it counted as a hole and turned the run red (#1390)."""
    if state is not None:
        record_failure(state, code, "No data" if exc is None else str(exc), today)
    if str(code) in unavailable_codes(state):
        job.setdefault("unavailable", []).append(code)
    else:
        job["errors"].append(f"No data for match {code}" if exc is None else f"Match {code}: {exc}")


def _canonical(state: Dict[str, Any]) -> Dict[str, Any]:
    """The state in a fixed order and without empty parts: the same bytes whatever the order it was built in."""
    out: Dict[str, Any] = {}
    for key in ("checked", "last_game", "empty"):
        if state.get(key):
            out[key] = state[key]
    down = state.get("feb_down") or {}
    if down:
        out["feb_down"] = {k: down[k] for k in ("runs", "first", "last") if k in down}
    marks = state.get("rechecked") or {}
    if marks:
        out["rechecked"] = {code: marks[code] for code in sorted(marks)}
    failed = state.get("failed") or {}
    if failed:
        out["failed"] = {code: {k: failed[code][k] for k in ("n", "first", "last", "why", "unavailable") if k in failed[code]} for code in sorted(failed)}
    return out


def load_state(db: Any, collection: str) -> Dict[str, Any]:
    doc = db.repository.connection.get_collection(META).find_one({"_id": collection}, {"refresh": 1}) or {}
    return dict(doc.get("refresh") or {})


def save_state(db: Any, collection: str, state: Dict[str, Any]) -> None:
    """Write the state in ``COLLECTION_META`` (only when it changed; an empty one removes the field and never creates a document)."""
    meta = db.repository.connection.get_collection(META)
    wanted = _canonical(state)
    stored = (meta.find_one({"_id": collection}, {"refresh": 1}) or {}).get("refresh") or {}
    if stored == wanted and list(stored) == list(wanted):
        return
    if wanted:
        meta.update_one({"_id": collection}, {"$set": {"refresh": wanted}}, upsert=True)
    elif meta.find_one({"_id": collection}) is not None:
        meta.update_one({"_id": collection}, {"$unset": {"refresh": ""}})
