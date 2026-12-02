"""What the generators of vectors do before they write a file (#1184): say what changed with respect to the file they replace and check invariants of the data.

The expected values are calculated by the Python code, so a bug there would become the reference the web is compared with. ``seal`` prints the cases that moved (by path, the first few) so that the
diff is read, and refuses to write data that breaks an invariant of the domain; ``INVARIANTS`` registers them by file name (``test_vector_seal`` checks the stored files keep them).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SHOWN = 10                                             # paths listed before «…and N more»
COMPLEMENT_TOLERANCE = 2e-4                            # two probabilities rounded to four decimals


def changes(old: Any, new: Any, path: str = "") -> List[str]:
    """The paths (``unit[3].r``) where ``new`` is not ``old``: a value that changed, a key or an element added or removed. Sorted; the order of the keys of an object does not count."""
    if isinstance(old, dict) and isinstance(new, dict):
        out: List[str] = []
        for key in sorted(set(old) | set(new)):
            here = f"{path}.{key}" if path else str(key)
            out += [here] if key not in old or key not in new else changes(old[key], new[key], here)
        return out
    if isinstance(old, list) and isinstance(new, list):
        out = []
        for i in range(max(len(old), len(new))):
            here = f"{path}[{i}]"
            out += [here] if i >= len(old) or i >= len(new) else changes(old[i], new[i], here)
        return out
    same = type(old) is type(new) and old == new
    return [] if same else [path]


def seal(path: Path, vectors: Any, text: str, invariants: Iterable[Callable[[Any], List[str]]] = ()) -> None:
    """Write ``text`` (the serialised ``vectors``) at ``path`` after checking ``invariants`` (each gives the violations it finds) and saying what changed; a violation exits without writing."""
    broken = [v for check in invariants for v in check(vectors)]
    if broken:
        print(f"{path.name}: NOT written, the data breaks {len(broken)} invariant(s):")
        for violation in broken[:SHOWN]:
            print(f"  - {violation}")
        raise SystemExit(1)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if old is None:
        print(f"{path.name}: new file")
    else:
        moved = changes(old, vectors)
        if not moved:
            print(f"{path.name}: unchanged")
        else:
            more = f" …and {len(moved) - SHOWN} more" if len(moved) > SHOWN else ""
            print(f"{path.name}: {len(moved)} change{'s' if len(moved) != 1 else ''}: {', '.join(moved[:SHOWN])}{more}")
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8", newline="\n")


def live_violations(vectors: Dict[str, Any]) -> List[str]:
    """The checkpoints of the engine: the score of a team never goes down, the clock never goes back and agrees with its period (``elapsed`` = start of the period + its length - what remains)."""
    from src.live_core.clock import period_length, period_start

    out: List[str] = []
    previous: Dict[str, Any] = {}
    last_elapsed = -1
    for i, cp in enumerate(vectors["expected"]["engine"]["checkpoints"]):
        if cp["elapsed"] != period_start(cp["period"]) + period_length(cp["period"]) - cp["remaining"]:
            out.append(f"checkpoint {i}: the clock says {cp['elapsed']} s but period {cp['period']} with {cp['remaining']} s left is {period_start(cp['period']) + period_length(cp['period']) - cp['remaining']} s")
        if cp["elapsed"] < last_elapsed:
            out.append(f"checkpoint {i}: the clock went back ({last_elapsed} to {cp['elapsed']} s)")
        for team, points in cp["score"].items():
            if points < previous.get(team, 0):
                out.append(f"checkpoint {i}: the score of {team} went down ({previous[team]} to {points})")
        previous, last_elapsed = cp["score"], cp["elapsed"]
    return out


_MIRROR = {"own": "rival", "rival": "own", "neutral": "neutral"}


def forecast_violations(vectors: Dict[str, Any]) -> List[str]:
    """The headline of the win probability: ``p`` is a probability in (0, 1), the home court helps whoever has it (the same matchup is worth more with it than on a neutral court, and that more than
    with the rival's) and the case of the other side of the same match (teams and court swapped) is its complement."""
    out: List[str] = []
    for competition in vectors["competitions"]:
        cases = {(c["own"], c["rival"], c["court"], c["gender"], c["pace"]): c for c in competition["headline"]}
        for (own, rival, court, gender, pace), case in cases.items():
            if not 0.0 < case["p"] < 1.0:
                out.append(f"{competition['league']}: probability {case['p']} of {own}-{rival} ({court}) is not in (0, 1)")
            if court == "own" and (neutral := cases.get((own, rival, "neutral", gender, pace))) and (away := cases.get((own, rival, "rival", gender, pace))):
                if not away["p"] <= neutral["p"] <= case["p"]:
                    out.append(f"{competition['league']}: the home court does not help {own}-{rival} (rival's court {away['p']}, neutral {neutral['p']}, own {case['p']})")
            twin = cases.get((rival, own, _MIRROR[court], gender, pace))
            if twin and abs(case["p"] + twin["p"] - 1.0) > COMPLEMENT_TOLERANCE:
                out.append(f"{competition['league']}: {own}-{rival} ({court}) {case['p']} and its mirror {twin['p']} are not complements")
    return out


INVARIANTS: Dict[str, List[Callable[[Any], List[str]]]] = {"vectors.json": [live_violations], "forecast.json": [forecast_violations]}
