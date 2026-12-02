"""The stored durations of the tests (``.test_durations``) from a real run of the CI (#1150).

``pytest-split`` balances the four shares of the backend with them. ``store_missing_durations.py`` only adds the modules that have none, measured on whatever machine; they are never refreshed,
so they drift from what the runners of the CI take (the shares of 26/11/2026: 236, 325, 321 and 377 s when on paper they were four of 1,235 s). The scheduled workflow ``test-durations.yml`` runs the whole
suite on a runner and stores its durations as an artifact, with this report in its summary:

    python scripts/stored_durations.py report durations.json      # how the shares would be balanced, and the longest tests
    python scripts/stored_durations.py refresh                    # downloads the artifact of the last successful run and merges it into .test_durations (needs gh)

``refresh`` takes the new duration of every test that ran, keeps those of the modules that did not run and drops those of modules that no longer exist.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List

ROOT = Path(__file__).resolve().parents[1]
DURATIONS = ROOT / ".test_durations"
WORKFLOW = "test-durations.yml"
ARTIFACT = "test-durations"


def balance(durations: Dict[str, float], shares: int = 4) -> List[Dict[str, Any]]:
    """How ``pytest-split`` (``--splitting-algorithm least_duration``) hands out the tests: the longest first, each to the share with the least time so far. ``[{seconds, tests}]``."""
    out: List[Dict[str, Any]] = [{"seconds": 0.0, "tests": []} for _ in range(shares)]
    for name, seconds in sorted(durations.items(), key=lambda kv: (-kv[1], kv[0])):
        share = min(out, key=lambda s: s["seconds"])
        share["seconds"] += seconds
        share["tests"].append(name)
    return out


def imbalance(shares: List[Dict[str, Any]]) -> float:
    """The gap between the longest and the shortest share over the mean one (0: balanced)."""
    times = [s["seconds"] for s in shares]
    mean = sum(times) / len(times) if times else 0.0
    return (max(times) - min(times)) / mean if mean else 0.0


def merge(stored: Dict[str, float], measured: Dict[str, float], existing: Iterable[str]) -> Dict[str, float]:
    """``stored`` with the durations of a run: a test that ran takes its new duration; a module that did not run keeps its old ones; a module that no longer exists (``existing`` are the
    ``test_*.py`` of ``tests/``) is dropped, and so is a test of a module that ran when it did not (it was deleted or renamed)."""
    existing = set(existing)
    ran = {key.split("::")[0].split("/")[-1] for key in measured}
    merged = {key: seconds for key, seconds in stored.items() if key.split("::")[0].split("/")[-1] in existing and key.split("::")[0].split("/")[-1] not in ran}
    merged.update({key: seconds for key, seconds in measured.items() if key.split("::")[0].split("/")[-1] in existing})
    return dict(sorted(merged.items()))


def report(durations: Dict[str, float], shares: int = 4, top: int = 10) -> str:
    """The markdown summary of a file of durations: the shares, how unbalanced they are and the longest tests (a test longer than a share fixes its minimum)."""
    split = balance(durations, shares)
    lines = ["## Shares", "", "| Share | Tests | Seconds |", "| --- | --- | --- |"]
    lines += [f"| Share {i + 1} | {len(s['tests'])} | {s['seconds']:.0f} |" for i, s in enumerate(split)]
    mean = sum(s["seconds"] for s in split) / shares
    lines += ["", f"Imbalance on paper: {imbalance(split):.1%} (the gap between the longest and the shortest over the mean of {mean:.0f} s); the total is {sum(durations.values()):.0f} s over {len(durations)} tests.",
              "", "## Longest tests", "", "| Test | Seconds |", "| --- | --- |"]
    lines += [f"| {name} | {seconds:.0f} |" for name, seconds in sorted(durations.items(), key=lambda kv: -kv[1])[:top]]
    return "\n".join(lines) + "\n"


def _existing(root: Path = ROOT) -> List[str]:
    return [p.name for p in (root / "tests").glob("test_*.py")]


def _download() -> Path:
    """The file of the last successful run of the scheduled workflow, in a temporary folder."""
    run = subprocess.run(["gh", "run", "list", "--workflow", WORKFLOW, "--status", "success", "--limit", "1", "--json", "databaseId", "-q", ".[0].databaseId"], capture_output=True, text=True, check=True).stdout.strip()
    if not run:
        raise SystemExit(f"No successful run of {WORKFLOW} yet: run it by hand (gh workflow run {WORKFLOW}).")
    folder = Path(tempfile.mkdtemp(prefix="durations-"))
    subprocess.run(["gh", "run", "download", run, "--name", ARTIFACT, "--dir", str(folder)], check=True)
    return folder / "durations.json"


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The stored durations of the tests from a real run of the CI")
    sub = parser.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("report", help="the shares and the longest tests of a file of durations")
    rep.add_argument("file", type=Path)
    rep.add_argument("--shares", type=int, default=4)
    refresh = sub.add_parser("refresh", help="merge the durations of the last scheduled run into .test_durations")
    refresh.add_argument("--from", dest="source", type=Path, help="a file of durations instead of the artifact of the last run")
    args = parser.parse_args(argv)
    if args.command == "report":
        print(report(json.loads(args.file.read_text(encoding="utf-8")), args.shares))
        return 0
    measured = json.loads((args.source or _download()).read_text(encoding="utf-8"))
    stored = json.loads(DURATIONS.read_text(encoding="utf-8"))
    merged = merge(stored, measured, _existing())
    DURATIONS.write_text(json.dumps(merged, indent=4) + "\n", encoding="utf-8")
    print(f".test_durations: {len(stored)} -> {len(merged)} tests; imbalance on paper {imbalance(balance(stored)):.1%} -> {imbalance(balance(merged)):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
