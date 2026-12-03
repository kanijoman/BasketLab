"""Report of a FBCYL recording (issue #444): is anything served WHILE the match is played? ``python -m src.live_prep.fbcyl_recording_report recordings/fbcyl-...``

The verdict reads the readings of the LIVE FEED of the web (``streaming/match-id/{adGameId}``, the one ``/directos`` shows the score with) against the calendar: if the number of moves
grows over several readings before the calendar says the match is played, FBCYL publishes during the game (GO for the live feed, #446); if it stays at 0 and jumps to the final figure when
the match ends, it is a post-match feed (NO-GO: FBCYL stays for analysis after the match). A recording that never asked the live feed (the first one, 31/10, only asked the endpoints that need
the id of the stats, which exists when the match is over) proves nothing about it: not conclusive. Standard library only.
"""

from __future__ import annotations

import glob
import gzip
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

MIN_DISTINCT = 3          # distinct non-empty counts before the end that make it a live feed


def _read(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _when(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def _finished_at(calendar: List[Dict[str, Any]]) -> Optional[datetime]:
    return next((_when(c["t"]) for c in calendar if (c.get("row") or {}).get("state") == "1"), None)


def readings(folder: Path) -> List[Dict[str, Any]]:
    """The successful readings of the moves endpoint: ``{t, n}`` in order."""
    return [{"t": _when(p["t"]), "n": p["n_moves"]} for p in _read(folder / "polls.jsonl") if p.get("endpoint") == "moves" and p.get("status") == 200 and "n_moves" in p]


def live_readings(folder: Path) -> List[Dict[str, Any]]:
    """The successful readings of the live feed of the web: ``{t, n}`` in order."""
    return [{"t": _when(p["t"]), "n": p["n_moves"]} for p in _read(folder / "polls.jsonl") if p.get("endpoint") == "live" and p.get("status") == 200 and "n_moves" in p]


def _bodies(folder: Path, endpoint: str) -> Dict[str, Any]:
    """The saved bodies of an endpoint in order of saving (file names ``NNNNN-<endpoint>-<sha8>``), keyed by the sha8."""
    out = {}
    for name in sorted(glob.glob(str(folder / "bodies" / f"*-{endpoint}-*.json.gz"))):
        out[Path(name).name.split("-")[-1].split(".")[0]] = json.loads(gzip.open(name).read())
    return out


def _move_key(move: Dict[str, Any]) -> tuple:
    """Identity of a move by its content (``eventUuid`` is missing in a quarter of the moves of the flow)."""
    return (move.get("period"), move.get("min"), move.get("sec"), move.get("idMove"), move.get("idTeam"), move.get("actorId"))


def _live_bodies(folder: Path) -> List[Dict[str, Any]]:
    """The bodies of the live feed in the order the content changed, as the recorder saved them (a body with moves only)."""
    return [b for b in _bodies(folder, "live").values() if isinstance(b, dict) and isinstance(b.get("moves"), list)]


def compare_flow_with_final(folder: Path) -> Optional[Dict[str, Any]]:
    """What the live flow gave against the final document of moves (#1176): moves of the final one the flow never showed, moves of the flow the final one does not keep, and readings that go back.

    The readings are applied as the engine does: one that goes back in (period, number of moves) is stale and discarded. Moves are compared as multisets by content. ``None`` when the recording has no bodies.
    """
    flow, finals = _live_bodies(Path(folder)), [b for b in _bodies(Path(folder), "moves").values() if isinstance(b, list)]
    if not flow or not finals:
        return None
    best, stale, seen = (0, 0), 0, Counter()
    for body in flow:
        mark = (body.get("period") or 0, len(body["moves"]))
        if mark < best:
            stale += 1
            continue
        best = mark
        for key, n in Counter(_move_key(m) for m in body["moves"]).items():
            seen[key] = max(seen[key], n)
    final = Counter(_move_key(m) for m in finals[-1])
    return {"final": sum(final.values()), "flow": sum(seen.values()), "only_final": sum((final - seen).values()), "only_flow": sum((seen - final).values()), "stale": stale, "readings": len(flow)}


def cadence(folder: Path) -> Optional[Dict[str, Any]]:
    """How often the CONTENT of the live feed changed (seconds between changes: median and p90), what the app can honestly say about the age of its data (#1175). ``None`` with fewer than two changes."""
    times = [_when(p["t"]) for p in _read(Path(folder) / "polls.jsonl") if p.get("endpoint") == "live" and p.get("status") == 200 and p.get("changed")]
    gaps = sorted((b - a).total_seconds() for a, b in zip(times, times[1:]))
    if not gaps:
        return None
    return {"changes": len(times), "median_s": round(statistics.median(gaps)), "p90_s": round(gaps[min(len(gaps) - 1, int(len(gaps) * 0.9))]), "max_s": round(gaps[-1])}


def verdict(folder: Path) -> Dict[str, Any]:
    folder = Path(folder)
    moves, live, calendar = readings(folder), live_readings(folder), _read(folder / "calendar.jsonl")
    if not moves and not live:
        return {"live": None, "reason": "no se leyó ningún movimiento: el partido no llegó a tener datos mientras se grababa", "final": 0, "before_end": []}
    ended = _finished_at(calendar)
    source = live or moves                       # the live feed when it was asked; the moves of after the match also prove a live feed if they grow during it
    final = max(r["n"] for r in live + moves)
    before_end = [r["n"] for r in source if ended is None or r["t"] < ended]
    distinct = sorted({n for n in before_end if n > 0})
    if len(distinct) >= MIN_DISTINCT and distinct[0] <= 0.8 * final:
        what = "el flujo en directo" if live else "los movimientos"
        return {"live": True, "reason": f"{what} crece durante el partido: {len(distinct)} lecturas distintas antes del final (de {distinct[0]} a {distinct[-1]} de {final})",
                "final": final, "before_end": before_end}
    if not live:
        return {"live": None, "reason": "no se sondeó el flujo en directo de la web (solo los endpoints de después del partido): no concluyente", "final": final, "before_end": before_end}
    return {"live": False, "reason": f"los movimientos aparecen de golpe: {max(before_end, default=0)} antes de que el calendario diga que el partido terminó y {final} al final",
            "final": final, "before_end": before_end}


def report(folder: Path) -> str:
    folder = Path(folder)
    result, calendar = verdict(folder), _read(folder / "calendar.jsonl")
    rows = [c["row"] for c in calendar if c.get("row")]
    live_seen = next((_when(c["t"]).strftime("%H:%M:%S") for c in calendar if (c.get("row") or {}).get("isLive")), None)
    ended = _finished_at(calendar)
    first_data = next((r for r in (live_readings(folder) or readings(folder)) if r["n"] > 0), None)
    lines = [f"# Grabación FBCYL: {folder.name}", ""]
    lines.append("**GO**: FBCYL publica durante el partido." if result["live"] else ("**NO-GO**: FBCYL no publica durante el partido." if result["live"] is False else "**NO CONCLUYENTE**: sin datos del flujo en directo."))
    lines += ["", f"- {result['reason']}.", f"- Movimientos finales: {result['final']}.",
              f"- Primera lectura con movimientos: {first_data['t'].strftime('%H:%M:%S') if first_data else 'ninguna'}.",
              f"- El calendario marcó «en directo»: {live_seen or 'nunca'}; partido jugado: {ended.strftime('%H:%M:%S') if ended else 'no visto'}.",
              f"- Filas del calendario guardadas: {len(rows)}; lecturas del flujo en directo: {len(live_readings(folder))}; lecturas de movimientos: {len(readings(folder))}."]
    diff, pace = compare_flow_with_final(folder), cadence(folder)
    if diff:
        lines.append(f"- Flujo contra documento final: {diff['only_final']} movimientos del documento final que el flujo no mostró y {diff['only_flow']} movimientos del flujo que el documento final no tiene "
                     f"({diff['final']} finales, {diff['flow']} vistos en el flujo); lecturas que retroceden: {diff['stale']} de {diff['readings']}.")
    if pace:
        lines.append(f"- El contenido del flujo cambió {pace['changes']} veces: mediana {pace['median_s']} s entre cambios, p90 {pace['p90_s']} s, máximo {pace['max_s']} s.")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    args = (argv if argv is not None else sys.argv[1:])
    if len(args) != 1:
        print("usage: python -m src.live_prep.fbcyl_recording_report <recording folder>", file=sys.stderr)
        return 2
    print(report(Path(args[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
