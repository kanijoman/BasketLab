"""Incremental FEB ingestion of one competition group (shared by the scrape API and the Atlas refresh job)."""

from __future__ import annotations

import gc
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional

from src.services.refresh_state import load_state, needs_recheck, record_recheck, record_success, report_failure, save_state, should_ask
from src.utils.time_utils import utc_now_naive

FEB_STATUS_FINISHED = "3"
FETCH_WORKERS = 3             # the matches to download are fetched by a small, polite pool (#1145): each is four requests in a row (token, box score, shots, play-by-play)


# A game cannot be live 8 hours after it started. FEB sometimes never marks a played game as finished (match 2537218 of 3a FEB, played on 11-10-2026, still shows
# status 1, «SCHEDULED», with its four quarters filled in): the rule "not finished means in progress" skipped it in every refresh and the refresh went red every time
# (issue #724). Past ``STALE_AFTER`` from its start, a game whose score of the four quarters is in is assumed finished.
STALE_AFTER = timedelta(hours=8)
QUARTERS_PLAYED = 4


def _four_quarters_filled(doc: Dict[str, Any]) -> bool:
    """``HEADER.QUARTERS.QUARTER`` has at least four quarters, each with the two scores (``scoreA``, ``scoreB``) as numbers; an overtime adds quarters, never removes."""
    quarters = (((doc or {}).get("HEADER") or {}).get("QUARTERS") or {}).get("QUARTER") or []
    filled = 0
    for quarter in quarters:
        try:
            int(quarter.get("scoreA"))
            int(quarter.get("scoreB"))
        except (AttributeError, TypeError, ValueError):
            continue
        filled += 1
    return filled >= QUARTERS_PLAYED


def is_in_progress(doc: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    """True when a FEB doc carries a status other than FINISHED ('3') and may still be played.

    Docs without ``HEADER.status`` (older data) are treated as finished. A game that started more than ``STALE_AFTER`` ago with its four quarters filled in is not in
    progress whatever status FEB shows: it is stored as it is, and a refresh of the last days replaces it if FEB corrects it.
    """
    status = (doc.get("HEADER") or {}).get("status")
    if status is None or str(status) == FEB_STATUS_FINISHED:
        return False
    played = _played(doc)
    if played is not None and _four_quarters_filled(doc) and (now or utc_now_naive()) - played > STALE_AFTER:
        return False
    return True


_CORRECTABLE = ("HEADER", "BOXSCORE", "PLAYBYPLAY", "SHOTCHART")


def _played(doc: Dict[str, Any]) -> Optional[datetime]:
    """When a game was played (``HEADER.starttime``, ``dd-mm-yyyy - hh:mm``), or ``None`` if it cannot be read."""
    try:
        return datetime.strptime(((doc or {}).get("HEADER") or {}).get("starttime") or "", "%d-%m-%Y - %H:%M")
    except ValueError:
        return None


def _due_for_recheck(db: Any, collection_name: str, code: str, since: datetime, state: Optional[Dict[str, Any]], now: datetime) -> bool:
    """A stored game inside the window of rechecks (#646) that was not looked at again in this half-day slot (#1145)."""
    played = _played(db.get_match_for_recheck(collection_name, int(code)))
    return played is not None and played >= since and needs_recheck(state, code, now)


def _recheck(job: Dict[str, Any], db: Any, fetch: Any, collection_name: str, code: str, since: datetime,
             state: Optional[Dict[str, Any]] = None, now: Optional[datetime] = None) -> None:
    """A stored game inside the window of rechecks (#646): download it again and replace it if FEB corrected it, at most once per slot (#1145). What is stored is never lost: a
    download that fails, comes empty or is unfinished leaves it as it is (and is not marked: the next refresh asks again)."""
    now = now or utc_now_naive()
    if not _due_for_recheck(db, collection_name, code, since, state, now):
        job["skipped"] += 1
        return
    stored = db.get_match_for_recheck(collection_name, int(code))
    job["rechecked"] += 1
    doc = fetch(code)
    if doc and state is not None:
        record_recheck(state, code, now)
    if not doc or is_in_progress(doc):
        job["skipped"] += 1
    elif any(doc.get(k) != stored.get(k) for k in _CORRECTABLE):
        if db.replace_boxscore(collection_name, code, doc):
            job["corrected"] += 1
        else:
            job["errors"].append(f"Match {code}: could not replace the stored game")
    else:
        job["skipped"] += 1


def _store_new(job: Dict[str, Any], db: Any, fetch: Any, collection_name: str, code: str, state: Optional[Dict[str, Any]], today: date) -> None:
    """A match that is not stored: download it and store it; one that does not arrive is remembered and told by ``report_failure``."""
    try:
        doc = fetch(code)
        if doc and is_in_progress(doc):
            # Storing a partial game would block the final one (document_exists).
            job["skipped"] += 1
        elif doc:
            db.insert_boxscore(collection_name, code, doc)
            job["stored"] = job.get("stored", 0) + 1
            if state is not None:
                record_success(state, code)
        else:
            report_failure(job, state, code, today)
    except Exception as exc:  # noqa: BLE001 - it is that match's error only
        report_failure(job, state, code, today, exc)


def store_feb_match(job: Dict[str, Any], db: Any, scraper: Any, session: Any, collection_name: str, code: str,
                    recheck_since: Optional[datetime] = None, state: Optional[Dict[str, Any]] = None, today: Optional[date] = None,
                    fetched: Optional[Dict[str, Any]] = None, now: Optional[datetime] = None) -> None:
    """Fetch and store a single FEB match; update job counters. With ``recheck_since`` a stored game played since then is downloaded again and
    replaced if it changed (late corrections of FEB, issue #646). With ``state`` (the refresh state of the collection, #924) a match that keeps failing stops being asked: after
    6 failures over 3 days it is «unavailable» (``job["unavailable"]``, not an error) and asked once a month. A stored game whose recheck fails is an error and no more: it did arrive.
    ``fetched`` are the downloads the pool already made (``_prefetch``): what it has for a code is used instead of asking (an exception it holds is that match's error)."""
    def fetch(match: str) -> Any:
        if fetched is not None and match in fetched:
            answer = fetched[match]
            if isinstance(answer, BaseException):
                raise answer
            return answer
        return scraper.fetch_boxscore(match, session)

    job["current_match"] = code
    today = today or utc_now_naive().date()
    try:
        if db.document_exists(collection_name, int(code)):
            if recheck_since is None:
                job["skipped"] += 1
            else:
                _recheck(job, db, fetch, collection_name, code, recheck_since, state, now)
        elif state is not None and not should_ask(state, code, today):
            job.setdefault("unavailable", []).append(code)
        else:
            _store_new(job, db, fetch, collection_name, code, state, today)
    except Exception as exc:
        job["errors"].append(f"Match {code}: {exc}")
    finally:
        job["done"] += 1


def _wants_download(db: Any, collection_name: str, code: str, since: Optional[datetime], state: Dict[str, Any], today: date, now: datetime) -> bool:
    """Whether ``store_feb_match`` will ask FEB for this match: it is not stored (and not an unavailable one that is not due) or it is stored inside the window of rechecks and due."""
    if db.document_exists(collection_name, int(code)):
        return since is not None and _due_for_recheck(db, collection_name, code, since, state, now)
    return should_ask(state, code, today)


def _prefetch(scraper: Any, session: Any, codes: list) -> Dict[str, Any]:
    """``{code: the game, or the exception it raised}`` of ``codes``, downloaded by ``FETCH_WORKERS`` at a time (#1145); what the pool cannot say is stored, in order, by the caller."""
    def one(code: str) -> Any:
        try:
            return scraper.fetch_boxscore(code, session)
        except Exception as exc:  # noqa: BLE001 - it is that match's error, told when it is stored
            return exc

    if not codes:
        return {}
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        return dict(zip(codes, pool.map(one, codes)))


def save_collection_meta(db: Any, collection_name: str, params: Any) -> None:
    """Remember the calendar URL/selection of the collection (used by the live match list)."""
    try:
        from src.services.collection_meta import save_feb_meta

        save_feb_meta(db, collection_name, params)
    except Exception:  # noqa: BLE001 - metadata is optional, never fail the scrape for it
        pass


def scrape_feb_collection(db: Any, params: Any, scraper: Optional[Any] = None,
                          job: Optional[Dict[str, Any]] = None, now: Optional[datetime] = None, today: Optional[date] = None) -> Dict[str, Any]:
    """Download every match of the selection that is not stored yet; returns the (given) job dict. When ``params.recheck_days`` is set, the stored
    games played in the last days are downloaded again and replaced if FEB corrected them (``rechecked`` and ``corrected`` count them).

    Raises on discovery failures; per-match failures are collected in ``job["errors"]``.
    """
    from src.database import get_collection_name

    if scraper is None:
        from src.scraper import FEBWebScraper

        scraper = FEBWebScraper()
    job = job if job is not None else {}
    job.setdefault("done", 0)
    job.setdefault("skipped", 0)
    job.setdefault("stored", 0)
    job.setdefault("errors", [])
    job.setdefault("rechecked", 0)
    job.setdefault("corrected", 0)
    job.setdefault("unavailable", [])
    collection_name = get_collection_name(params.competition_label, params.season_label, params.group_label)
    job["collection"] = collection_name
    save_collection_meta(db, collection_name, params)

    job["status"] = "discovering"
    _, session = scraper.get_page_content(params.year)
    match_codes = scraper.get_matches(params.season_value, params.group_value, params.year, session,
                                      url=params.competition_url)
    job["total"] = len(match_codes)
    job["status"] = "running"
    days = getattr(params, "recheck_days", 0) or 0
    since = (now or utc_now_naive()) - timedelta(days=days) if days else None
    state = load_state(db, collection_name)
    today = today or (now or utc_now_naive()).date()
    moment = now or utc_now_naive()
    wanted = [c for c in match_codes if _wants_download(db, collection_name, c, since, state, today, moment)]
    fetched = _prefetch(scraper, session, wanted)
    for code in match_codes:
        store_feb_match(job, db, scraper, session, collection_name, code, since, state, today, fetched, moment)
        if job["done"] % 10 == 0:
            gc.collect()
    save_state(db, collection_name, state)
    job["status"] = "done"
    job["current_match"] = None
    return job
