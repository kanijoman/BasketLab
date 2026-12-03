"""How fresh the archive of FEB and FBCYL is, for the manifest of ``web-data`` (#1147): when the refresh last tried and when it last worked.

The external sources already said it (``external.refresh``, ``web-data-ext``, #884). The refresh of the archive is ONE workflow (``archive-refresh.yml``) for FEB and FBCYL, so its runs on GitHub are the
truth: the newest that finished, whether it worked or not, is the last attempt, and the newest that worked is the last good data. A cancelled run (a newer one took its place), one that is still going or one
of a pull request says nothing. The publication asks for them with its own token; when they cannot be had it publishes no freshness at all, and the web, which only warns when it knows, says nothing.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Callable, Dict, List, Mapping, Optional

log = logging.getLogger(__name__)
WORKFLOW = "archive-refresh.yml"
API = "https://api.github.com"
SOURCES = ("feb", "fbcyl")                  # the one run refreshes both
EVENTS = ("schedule", "workflow_dispatch", "workflow_run")          # not a pull request: it only validates the catalogue
RUNS = 30                                   # per page
PAGES = 5                                   # at most: far more than needed to find the last good run (three a day, more at the weekend); a refresh failing for days must not hide it (#1250)


def _counts(run: Mapping[str, Any]) -> bool:
    return run.get("status") == "completed" and run.get("conclusion") in ("success", "failure") and run.get("event") in EVENTS and bool(run.get("updated_at"))


def freshness_from_runs(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """``[{source, state, ok, last_ok?, finished}]`` of FEB and FBCYL from the runs of the refresh, in any order; none when no run says anything."""
    done = sorted((r for r in runs if _counts(r)), key=lambda r: r["updated_at"], reverse=True)
    if not done:
        return []
    last = done[0]
    good = next((r for r in done if r["conclusion"] == "success"), None)
    entry: Dict[str, Any] = {"state": "ok" if last["conclusion"] == "success" else "failed", "ok": last["conclusion"] == "success",
                             **({"last_ok": good["updated_at"]} if good else {}), "finished": last["updated_at"]}
    return [{"source": source, **entry} for source in SOURCES]


def fetch_runs(repository: str, token: str, get: Optional[Callable[..., Any]] = None) -> List[Dict[str, Any]]:
    """The completed runs of the refresh, newest first, from the GitHub API: page after page until there is a run that counts and one that worked (or the history ends, or ``PAGES``)."""
    if get is None:
        import requests

        get = requests.get
    runs: List[Dict[str, Any]] = []
    for page in range(1, PAGES + 1):
        response = get(f"{API}/repos/{repository}/actions/workflows/{WORKFLOW}/runs", timeout=20, params={"status": "completed", "per_page": RUNS, "page": page},
                       headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        response.raise_for_status()
        found = response.json().get("workflow_runs")
        if not isinstance(found, list):
            raise ValueError("the answer has no list of runs")
        runs += found
        if not found or any(_counts(r) and r["conclusion"] == "success" for r in runs):
            break
    return runs


def archive_freshness(env: Optional[Mapping[str, str]] = None, get: Optional[Callable[..., Any]] = None) -> List[Dict[str, Any]]:
    """The freshness of FEB and FBCYL for the manifest, or an empty list when the token or the repository are not there (a local run) or the API fails: it never stops a publication."""
    env = os.environ if env is None else env
    token, repository = env.get("GITHUB_TOKEN"), env.get("GITHUB_REPOSITORY")
    if not token or not repository:
        return []
    try:
        return freshness_from_runs(fetch_runs(repository, token, get))
    except Exception as error:  # noqa: BLE001 - the freshness is a notice, not data
        log.warning("no freshness of the archive published: %s", error)
        return []
