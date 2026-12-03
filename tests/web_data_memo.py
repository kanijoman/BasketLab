"""The rows and the reports of a competition, computed once per process (#1148).

The tests of the publication (``test_local_web_data*``, ``test_scouting_export``) are about what is written, kept, reused or removed, not about what the exporter of the rows or the builder of the
reports say (their own tests do, ``test_local_export``, ``test_local_team_reports``). Both go through the aggregations of mongomock, which copy the whole season again and again: ~50 s of every
test of the publication. Here each is computed from the REAL games the first time it is asked and the next time the same games come, the answer is the one already computed. The key is the content of
the collection, so a test that changes a game gets the rows and the reports of that game, never a stale copy.
"""
from __future__ import annotations

import copy
import hashlib
from typing import Any, Callable, Dict

_CACHE: Dict[Any, Any] = {}


def _digest(collection: Any) -> str:
    docs = collection._store._documents.values()               # what mongomock holds, read without the copy that ``find`` makes of every document
    return hashlib.sha256(repr(list(docs)).encode("utf-8")).hexdigest()


def memoized(kind: str, real: Callable[..., Any], key_of: Callable[..., Any], wrap: Callable[[Any], Any] = lambda value: value) -> Callable[..., Any]:
    """``real`` answering from the cache when its input (``key_of``) is one it already saw."""
    def call(*args: Any, **kwargs: Any) -> Any:
        key = (kind, key_of(*args, **kwargs))
        if key not in _CACHE:
            _CACHE[key] = wrap(real(*args, **kwargs))
        return copy.deepcopy(_CACHE[key])

    return call


def install(monkeypatch: Any) -> None:
    """Make ``export_collection`` (rows), ``build_reports`` (reports), ``section_payload`` (every section) and ``section_versions`` (the hash of the code of the sections: it parses ~4,000 modules every time) remember what they answered."""
    from src.local_data import sections, team_reports, web_data

    def exporters() -> tuple:                                  # a test that swaps an exporter for its own fake must not share the answers of the real one
        return tuple(id(getattr(sections, n)) for n in sorted(dir(sections)) if n.startswith("export_"))

    monkeypatch.setattr(web_data, "section_payload", memoized(
        "section", web_data.section_payload, lambda section, handler, db, name, members=None: (section, name, _digest(db[name]), exporters(), None if members is None else tuple(members))))

    monkeypatch.setattr(web_data, "section_versions", memoized("versions", web_data.section_versions, lambda modules, *a, **k: (repr(modules), a, repr(k))))
    monkeypatch.setattr(web_data, "export_collection", memoized("rows", web_data.export_collection, lambda col, name: (name, _digest(col))))
    monkeypatch.setattr(team_reports, "build_reports", memoized(
        "reports", team_reports.build_reports, lambda handler, name, members=None: (name, _digest(handler.connection.client["BASKETBALL"][name]), None if members is None else tuple(members)), wrap=list))
