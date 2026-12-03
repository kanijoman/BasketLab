"""What a publication cost (#1139): the same instrumentation for ``web-data``, ``web-data-ext``, ``talent-data`` and ``live-packages``.

A ``BuildStats`` is the ``on_section(competition, section, seconds, reused)`` of a publication; ``finish(out_dir)`` writes ``build-stats.json`` next to the manifest (seconds and reuse by section, seconds by
competition, the slowest pairs and the size of what is published, by top folder) and appends the same as a table to ``GITHUB_STEP_SUMMARY``. The file changes on every run: the workflows that skip
the commit when nothing changed leave it out of that check.
"""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

STATS = "build-stats.json"
SLOWEST = 20


class BuildStats:
    """Collects what each ``(competition, section)`` of one publication cost; the seconds of the whole run go from its creation to ``finish``."""

    def __init__(self, publication: str, clock: Callable[[], float] = time.time) -> None:
        self.publication = publication
        self._clock = clock
        self._started = clock()
        self._calls: List[tuple] = []

    def __call__(self, competition: str, section: str, seconds: float, reused: bool) -> None:
        self._calls.append((competition, section, float(seconds), bool(reused)))

    def report(self, out_dir: Path) -> Dict[str, Any]:
        sections: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"seconds": 0.0, "computed": 0, "reused": 0})
        competitions: Dict[str, float] = defaultdict(float)
        for competition, section, seconds, reused in self._calls:
            sections[section]["seconds"] += seconds
            sections[section]["reused" if reused else "computed"] += 1
            competitions[competition] += seconds
        slowest = sorted((c for c in self._calls if not c[3]), key=lambda c: (-c[2], c[0], c[1]))[:SLOWEST]
        return {"publication": self.publication, "seconds": round(self._clock() - self._started, 1),
                "sections": {s: {**v, "seconds": round(v["seconds"], 1)} for s, v in sorted(sections.items())},
                "competitions": {c: round(v, 1) for c, v in sorted(competitions.items())},
                "slowest": [{"competition": c, "section": s, "seconds": round(t, 1)} for c, s, t, _ in slowest], "size": published_size(out_dir)}

    def finish(self, out_dir: Any, env: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
        """Write ``build-stats.json`` in ``out_dir`` and append the summary to the step's (``GITHUB_STEP_SUMMARY``, when set); returns what was written."""
        out_dir = Path(out_dir)
        report = self.report(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / STATS).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        summary = (os.environ if env is None else env).get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write(markdown(report))
        return report


def published_size(out_dir: Path) -> Dict[str, Any]:
    """Files and bytes of what is published, in all and by top folder (``.`` for the root): the clone of the branch (``.git``) and the stats themselves are not counted."""
    folders: Dict[str, Dict[str, int]] = defaultdict(lambda: {"files": 0, "bytes": 0})
    if Path(out_dir).is_dir():
        for path in Path(out_dir).rglob("*"):
            relative = path.relative_to(out_dir).parts
            if not path.is_file() or relative[0] == ".git" or relative == (STATS,):
                continue
            folder = folders[relative[0] if len(relative) > 1 else "."]
            folder["files"] += 1
            folder["bytes"] += path.stat().st_size
    return {"files": sum(f["files"] for f in folders.values()), "bytes": sum(f["bytes"] for f in folders.values()), "folders": dict(sorted(folders.items()))}


def markdown(report: Mapping[str, Any]) -> str:
    """The summary of the step: the run, a row per section, a row per competition (the slowest first) and the slowest pairs."""
    size = report["size"]
    lines = [f"## {report['publication']}", "", f"{report['seconds']:.0f} s · {size['files']} ficheros · {size['bytes'] / 1024 / 1024:.1f} MB", "",
             "| Sección | Calculadas | Reutilizadas | Segundos |", "|---|---:|---:|---:|"]
    lines += [f"| {s} | {v['computed']} | {v['reused']} | {v['seconds']:.1f} |" for s, v in report["sections"].items()]
    if report["competitions"]:
        lines += ["", "| Competición | Segundos |", "|---|---:|"]
        lines += [f"| {c} | {s:.1f} |" for c, s in sorted(report["competitions"].items(), key=lambda item: (-item[1], item[0]))]
    if report["slowest"]:
        lines += ["", "Las más lentas:", ""] + [f"- {e['competition']} · {e['section']}: {e['seconds']:.1f} s" for e in report["slowest"][:10]]
    return "\n".join(lines) + "\n\n"
