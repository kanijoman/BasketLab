"""The pure metrics of the rotation analysis (``RotationService``), apart so that the service is about reading the games (#1216): Gini and coefficient of variation of
the minutes, their mean per game, the top-N share of the minutes, the labels, the most frequent starters, the significant players, the substitutions grouped by moment
and the share of the starting five. Standard library only; the thresholds are here.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Dict, List, Set, Tuple

# Gini thresholds for rotation classification
_GINI_AMPLIA = 0.15
_GINI_EQUILIBRADA = 0.25

# CV thresholds
_CV_HOMOGENEOUS = 20.0
_CV_MODERATE = 40.0

# Simultaneous-substitution tolerance in seconds
_SIMULTANEOUS_WINDOW_S = 1



def compute_per_game_pct(
    per_game_minutes: List[Dict[str, float]],
    n: int,
) -> Tuple[float, float]:
    """For each game take the top-N players by minutes; return (mean%, std%) across games.

    A player is MARGINAL only if BOTH conditions hold:
    In each game the top-N is dynamic (whoever played most that night),
    regardless of their season standing.  This captures rotation width
    game-by-game: if a team always uses exactly 8 different players,
    per-game top-8 ≈ 100% even if the identity of those 8 varies.

    Args:
        per_game_minutes: list of {player_id: minutes_in_game} dicts, one per game.
        n: size of the top group (5 or 8).

    Returns:
        (mean_pct, population_std_pct), both rounded to 1 decimal.
    """
    pcts: List[float] = []
    for game_min in per_game_minutes:
        total = sum(game_min.values())
        if total < 1e-9:
            continue
        top_n = sum(sorted(game_min.values(), reverse=True)[:n])
        pcts.append(top_n / total * 100)
    if not pcts:
        return 0.0, 0.0
    mean = sum(pcts) / len(pcts)
    variance = sum((p - mean) ** 2 for p in pcts) / len(pcts)
    std = math.sqrt(variance)
    return round(mean, 1), round(std, 1)

def compute_per_game_gini(
    per_game_minutes: List[Dict[str, float]],
    significant_ids: Set[str],
) -> Tuple[float, float]:
    """Compute Gini per game (significant players only), return (mean, pop_std).

    Only minutes for players in *significant_ids* are considered; marginal
    players are excluded game-by-game so they don't distort the measure.
    Games where none of the significant players have minutes are skipped.

    Returns:
        (mean_gini, population_std_gini), both rounded to 4 decimal places.
    """
    values: List[float] = []
    for game_min in per_game_minutes:
        mins = [m for pid, m in game_min.items() if pid in significant_ids]
        if not mins:
            continue
        values.append(compute_gini(mins))
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    std = math.sqrt(variance)
    return round(mean, 4), round(std, 4)

def compute_per_game_cv(
    per_game_minutes: List[Dict[str, float]],
    significant_ids: Set[str],
) -> Tuple[float, float]:
    """Compute CV per game (significant players only), return (mean%, pop_std%).

    Analogous to _compute_per_game_gini but uses coefficient of variation.
    Returns:
        (mean_cv, population_std_cv), both rounded to 1 decimal place.
    """
    values: List[float] = []
    for game_min in per_game_minutes:
        mins = [m for pid, m in game_min.items() if pid in significant_ids]
        if not mins:
            continue
        values.append(compute_cv(mins))
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    std = math.sqrt(variance)
    return round(mean, 1), round(std, 1)

def compute_gini(values: List[float]) -> float:
    """Compute Gini coefficient for a list of values."""
    if not values:
        return 0.0
    vals = sorted(float(v) for v in values)
    n = len(vals)
    total = sum(vals)
    if total == 0:
        return 0.0
    cumsum = 0.0
    for i, v in enumerate(vals):
        cumsum += v * (2 * (i + 1) - n - 1)
    return cumsum / (n * total)

def compute_cv(values: List[float]) -> float:
    """Coefficient of variation = std / mean × 100, capped at 200%."""
    if not values:
        return 0.0
    n = len(values)
    mean = sum(values) / n
    if mean < 1e-9:
        return 200.0
    variance = sum((v - mean) ** 2 for v in values) / n
    cv = math.sqrt(variance) / mean * 100
    return min(cv, 200.0)

def rotation_label(gini: float) -> str:
    if gini < _GINI_AMPLIA:
        return "Rotación amplia"
    if gini < _GINI_EQUILIBRADA:
        return "Rotación equilibrada"
    return "Rotación corta"

def cv_label(cv: float) -> str:
    if cv < _CV_HOMOGENEOUS:
        return "Muy homogéneo"
    if cv < _CV_MODERATE:
        return "Moderado"
    return "Heterogéneo"

def aggregate_starters(
    per_game_starters: List[Set[str]]
) -> Tuple[Set[str], Dict[str, int]]:
    """Return (top_5_set, per_player_starter_counts) across all games.

    top_5_set: the 5 players who appeared most often in the starting lineup
        (plurality vote — the "most common" starting five).
    per_player_starter_counts: maps player_id → number of games they started.
    """
    if not per_game_starters:
        return set(), {}
    counter: Counter = Counter()
    for s in per_game_starters:
        for pid in sorted(s):                    # a set has no order: the tie of the last place would depend on the hash seed (#828)
            counter[pid] += 1
    top_5 = {pid for pid, _ in sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:5]}
    return top_5, dict(counter)

def filter_significant_players(
    player_stats: Dict[str, Dict],
    total_games: int,
    min_games_pct: float = 0.15,
    min_avg_min: float = 5.0,
) -> Set[str]:
    """Return the set of player IDs considered significant for analysis.

    A player is SIGNIFICANT only if BOTH conditions hold:
      - games_played >= min_games_pct * total_games   (a share of the TEAM's games)
      - avg_min_per_game >= min_avg_min

    A player failing EITHER condition is considered marginal (e.g. a player
    who appeared in many games for 1-2 minutes each, or played only a few
    games regardless of minutes).

    The thresholds are RELATIVE (issue #757): absolute ones (5 games and 100
    minutes) are meant for a whole season and, at the start of one, left a
    team with three players of twelve (or none, and then the fallback below
    kept everybody). 15 % is the 5 games of a season of about 33; 5 minutes
    on average is the 100 minutes of about 20 games.

    Falls back to all players when the filtered set would be empty (e.g.
    very short seasons with little data).
    """
    needed = min_games_pct * total_games
    significant = {
        pid for pid, s in player_stats.items()
        if s["games_played"] + 1e-9 >= needed and s["avg_min_per_game"] >= min_avg_min
    }
    # Safety fallback: never return an empty set
    return significant if significant else set(player_stats.keys())

def count_substitutions(
    timestamps: List[int]
) -> Tuple[int, int]:
    """Group substitution event timestamps into combined + individual counts.

    Events within _SIMULTANEOUS_WINDOW_S seconds of each other belong to
    the same combined substitution moment.

    Returns:
        (total_combined, total_individual)
    """
    if not timestamps:
        return 0, 0
    sorted_ts = sorted(timestamps)
    total_individual = len(sorted_ts)
    combined = 1
    prev = sorted_ts[0]
    for ts in sorted_ts[1:]:
        if ts - prev > _SIMULTANEOUS_WINDOW_S:
            combined += 1
        prev = ts
    return combined, total_individual

def compute_percentages(
    player_stats: Dict[str, Dict],
    starting_ids: List[str],
) -> Dict[str, float]:
    """Compute pct_minutes for the identified starting five.

    Formula: sum(group_avg_min) / sum(ALL_significant_avg_min) × 100.
    """
    total_avg_min = sum(s["avg_min_per_game"] for s in player_stats.values())
    denominator = total_avg_min if total_avg_min > 1e-9 else 1.0

    def _pct_for_group(ids: List[str]) -> float:
        valid = [player_stats[pid]["avg_min_per_game"] for pid in ids if pid in player_stats]
        return (sum(valid) / denominator * 100) if valid else 0.0

    return {
        "pct_minutes_starting_five": _pct_for_group(list(starting_ids)),
    }
