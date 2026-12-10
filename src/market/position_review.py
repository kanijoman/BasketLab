"""The list «revisar posición» of the coverage report (#1316, decision of 11/12/2026): an INTERNAL worklist for the staff, never shown to a club.

FEB leaves the position to the club and it is often wrong. The role of a player (z-scores of his competition, ``profile.add_profiles``) lies on ONE axis, interior to exterior (rebounds, blocks and 2-point
shots up; assists and 3-point shots down), and the declared position follows it (Spearman 0.76 over 8,648 published rows). A least-squares line over every eligible row of the publication says where the role
of a player puts him on the scale Base-Escolta-Alero-Ala-Pívot-Pívot, and the persons whose declared position is ``STEPS`` (2) or more steps away are listed: 2.6 % of the rows, 19 persons of the last season, and
40 % of them again the next season against 2.5 % for anybody. One step is the variety of profiles and never fires. The latest season of a person speaks (the row with most minutes of it; a FBCYL row linked to
a FEB person counts under him) and a position the staff decided (``bio_trust`` ``staff``) leaves the list. Below ``MIN_FIT_ROWS`` rows the line would not mean anything: no list. Pure functions."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

ORDER = ("Base", "Escolta", "Alero", "Ala-Pívot", "Pívot")
INNER = ("orb40", "drb40", "blk40", "fg2a40")                  # up with the interior positions
OUTER = ("ast40", "fg3a40")                                    # down with them
STEPS = 2.0
MIN_FIT_ROWS = 200


def _score(role: Mapping[str, Any]) -> Optional[float]:
    try:
        return sum(role[d] for d in INNER) / len(INNER) - sum(role[d] for d in OUTER) / len(OUTER)
    except (KeyError, TypeError):
        return None


def _judged(rows_by_key: Mapping[str, Iterable[Mapping[str, Any]]]) -> List[Tuple[str, str, Mapping[str, Any], str, int, float]]:
    """``(key, season, row, person, declared index, score)`` of the rows that can be judged: eligible, with a role and one of the five positions."""
    out = []
    for key in sorted(rows_by_key):
        season = key.split("|")[-1]
        for row in rows_by_key[key]:
            score = _score(row["role"]) if row.get("eligible") and isinstance(row.get("role"), Mapping) else None
            if score is not None and row.get("position") in ORDER:
                out.append((key, season, row, str(row.get("linked_to") or row["person_id"]), ORDER.index(row["position"]), score))
    return out


def _fit(judged: List[Tuple[str, str, Mapping[str, Any], str, int, float]]) -> Optional[Tuple[float, float]]:
    """``(intercept, slope)`` of the declared index against the score, or ``None`` when there are too few rows or the scores do not vary."""
    n = len(judged)
    if n < MIN_FIT_ROWS:
        return None
    mean_s, mean_k = sum(j[5] for j in judged) / n, sum(j[4] for j in judged) / n
    var = sum((j[5] - mean_s) ** 2 for j in judged)
    if var <= 0:
        return None
    slope = sum((j[5] - mean_s) * (j[4] - mean_k) for j in judged) / var
    return mean_k - slope * mean_s, slope


def position_review(rows_by_key: Mapping[str, Iterable[Mapping[str, Any]]], limit: int = 100) -> Dict[str, Any]:
    """``{"steps", "rows" (the rows the line was fitted on), "persons": [{person_id, name, declared, plays_like, steps, minutes, competition}]}``, by minutes then id.

    The LATEST season of a person speaks (the row of it with most minutes, then by competition and team so the order of the rows never matters) even when that row cannot be judged (too few minutes to be
    eligible): then he is not listed, an older discrepancy is not today's. The line is clamped to the scale before the distance, so a Pívot who plays far beyond a Pívot is not a discrepancy."""
    materialised = {key: list(rows) for key, rows in rows_by_key.items()}
    judged = _judged(materialised)
    fit = _fit(judged)
    review: Dict[str, Any] = {"steps": STEPS, "rows": len(judged), "persons": []}
    if fit is None:
        return review
    intercept, slope = fit
    latest: Dict[str, Tuple[Tuple[str, float, str, str], str, Mapping[str, Any]]] = {}
    for key in sorted(materialised):
        for row in materialised[key]:
            who = str(row.get("linked_to") or row["person_id"])
            rank = (key.split("|")[-1], float(row.get("minutes") or 0), key, str(row.get("team_id")))
            if who not in latest or rank > latest[who][0]:
                latest[who] = (rank, key, row)
    persons = []
    for who, (_, key, row) in latest.items():
        score = _score(row["role"]) if row.get("eligible") and isinstance(row.get("role"), Mapping) else None
        if score is None or row.get("position") not in ORDER or (row.get("bio_trust") or {}).get("position") == "staff":
            continue
        declared, predicted = ORDER.index(row["position"]), min(max(intercept + slope * score, 0.0), float(len(ORDER) - 1))
        if abs(declared - predicted) >= STEPS:
            persons.append({"person_id": who, "name": str(row.get("full_name") or row.get("name") or ""), "declared": ORDER[declared], "plays_like": ORDER[int(round(predicted))],
                            "steps": round(abs(declared - predicted), 1), "minutes": int(round(float(row.get("minutes") or 0))), "competition": key})
    persons.sort(key=lambda p: (-p["minutes"], p["person_id"]))
    review["persons"] = persons[:limit]
    return review
