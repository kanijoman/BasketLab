"""The sections to compute, computed in parallel (#945, #1137).

A change of the code that every section shares (the formulas of ``live_core``) recomputes every section of every competition: on 16/11/2026 lineups and IN/OUT of the 366
competitions were 100 of the 118 minutes of the run, one after the other, on a runner with 4 cores, and the publication did not fit in its time (#944). Every competition is
independent, so ``publish_web_data`` reads the fingerprints of every competition first (rows and derived figures: cheap) and hands EVERY section that will be computed (its code
changed, its games changed, the previous publication never saw it or its file is gone, #1137) to a runner before publishing the competitions, and seals each one as it arrives.

``in_processes`` is the runner of ``run_web_data.py``: ``spawn`` processes (a clean interpreter, no database client inherited from this one: a pymongo client must not cross a
fork), each with its own handler (``shared_handler``, from the same environment). A spawned process imports the script that started it again (as ``__mp_main__``): the
entry point must keep its work under ``if __name__ == "__main__"`` (``run_web_data.py`` does; a smoke script without it made every worker publish again and fail). The tests
run the publication with a runner in their own process (their database is there).
"""
from __future__ import annotations

import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from multiprocessing import get_context
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Tuple

Task = Tuple[str, str]                                           # (competition, section)
Payload = Optional[Dict[str, Any]]                               # what the exporter says; None: nothing to publish
Computed = Tuple[Task, Payload, float]                           # and what it cost, in seconds
Runner = Callable[[List[Task], Mapping[str, List[str]]], Iterable[Computed]]       # the tasks and the members of each competition that has them (#1136)


def _from_the_shared_handler(task: Task, members: Optional[List[str]] = None) -> Payload:
    from src.database.shared_handler import shared_handler
    from src.local_data.sections import section_payload

    name, section = task
    handler = shared_handler()
    return section_payload(section, handler, handler.connection.client["BASKETBALL"], name, members)


def _timed(compute: Callable[[Task, Optional[List[str]]], Payload], task: Task, members: Optional[List[str]]) -> Computed:
    started = time.time()
    return task, compute(task, members), time.time() - started


def in_processes(workers: int, compute: Callable[[Task, Optional[List[str]]], Payload] = _from_the_shared_handler) -> Runner:
    """A runner of the tasks in ``workers`` processes; the results come as they are done. A task that fails stops the rest (what has not started is cancelled) and fails the
    publication, as it would in series: nothing is published half done (``web-data.yml`` publishes only after a successful build)."""
    def run(tasks: List[Task], members: Optional[Mapping[str, List[str]]] = None) -> Iterator[Computed]:
        if not tasks:
            return
        pool = ProcessPoolExecutor(max_workers=max(1, min(workers, len(tasks))), mp_context=get_context("spawn"))
        try:
            pending = {pool.submit(_timed, compute, task, (members or {}).get(task[0])) for task in tasks}
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)     # each one as soon as it is done (a failure too): the payloads are not held until the end
                for future in done:
                    yield future.result()
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
    return run


def precompute(tasks: List[Task], runner: Runner, seal: Callable[[Task, Payload], Optional[Dict[str, Any]]],
               on_section: Optional[Callable[[str, str, float, bool], None]], members: Optional[Mapping[str, List[str]]] = None) -> Dict[Task, Optional[Dict[str, Any]]]:
    """The entry of every task, sealed as its payload arrives (the payload is not kept: only the entry), and what each cost to ``on_section``; ``members`` go to the runner (#1136)."""
    entries: Dict[Task, Optional[Dict[str, Any]]] = {}
    for task, payload, seconds in runner(tasks, members or {}):
        entries[task] = seal(task, payload)
        if on_section:
            on_section(task[0], task[1], seconds, False)
    return entries
