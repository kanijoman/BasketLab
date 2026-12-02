"""The study of the seeds of the ratings (#1168, #1169; ``docs/evaluaciones/2026-12-02_siembra-de-ratings.md``): ``python scripts/seed_study.py ARCHIVE_DIR [--seasons 2023 2024 2025]``.

``ARCHIVE_DIR`` is a checkout of the private archive (``<propietario>/basketlab-archive``: a ``*.jsonl.gz`` per collection, a document per game). For each season it forecasts every game of the regular
leagues of the ladder of FEB FROM THE FIRST ONE, with the Kalman rating of production, the sigma and the home court of the family, and several ways of starting the ratings:
``none`` (every team at 0), ``carry`` (the ones that stay with their final rating of last season), ``production`` (``season_seed``: carry plus the mean of their kind for the promoted, relegated and new),
``k=0.8`` and ``variance 30`` (the carry shrunk or less sure), ``recenter`` (the ratings re-centred after each result). The seeds of each season come only from the seasons before it. Prints the log loss by
games played, with the difference against ``carry`` and its 95 % interval (paired bootstrap).
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from src.live_prep.season_seed import CompetitionSeeds, Game, GroupSeason, group_of, parse_collection, seeds_for  # noqa: E402
from src.live_prep.team_rating import CARRY_VARIANCE, TeamRatings  # noqa: E402

SIGMA = {"M": 15.0, "F": 14.0}
HOME = {"M": 7.0, "F": 5.0}
POLICIES: Dict[str, Dict[str, Any]] = {
    "none": {"carry": False, "kinds": False},
    "carry": {"carry": True, "kinds": False},
    "production": {"carry": True, "kinds": True},
    "k=0.8": {"carry": True, "kinds": False, "k": 0.8},
    "variance 30": {"carry": True, "kinds": False, "variance": 30.0},
    "recenter": {"carry": True, "kinds": False, "recenter": True},
}
BUCKETS: List[Tuple[str, Any]] = [("all", lambda n: True), ("0-2", lambda n: n <= 2), ("3-5", lambda n: 3 <= n <= 5), ("6-9", lambda n: 6 <= n <= 9), ("10-19", lambda n: 10 <= n <= 19), ("20+", lambda n: n >= 20)]


def _start(text: Any) -> Tuple[int, ...]:
    import re

    match = re.match(r"(\d\d)-(\d\d)-(\d{4}) - (\d\d):(\d\d)", str(text or ""))
    return (1, int(match.group(3)), int(match.group(2)), int(match.group(1)), int(match.group(4)), int(match.group(5))) if match else (2,)


def load_archive(directory: Path) -> List[GroupSeason]:
    """The regular leagues of the ladder of the archive in ``directory``, their games in the order they were played (a game without final score or code-less teams are kept: the rating needs only the score)."""
    out: List[GroupSeason] = []
    for path in sorted(Path(directory).glob("*.jsonl.gz")):
        name = unquote(path.name[: -len(".jsonl.gz")].replace("~", "%"))
        if not parse_collection(name):                         # FBCYL and the rest have no HEADER.TEAM: only the regular leagues of the ladder are read
            continue
        rows = []
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                header = json.loads(line)["HEADER"]
                teams = header["TEAM"]
                try:
                    points = float(teams[0]["pts"]), float(teams[1]["pts"])
                except (TypeError, ValueError, KeyError):
                    continue
                if len(teams) == 2 and "FINAL" in str(header.get("time") or "FINAL").upper():
                    rows.append((_start(header.get("starttime")), Game(str(teams[0]["id"]), str(teams[1]["id"]), teams[0].get("teamCode"), teams[1].get("teamCode"), *points)))
        group = group_of(name, [g for _, g in sorted(rows, key=lambda r: r[0])])
        if group:
            out.append(group)
    return out


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _seed(seeds: CompetitionSeeds, code: str, policy: Dict[str, Any]) -> Any:
    if code in seeds.stay:
        return (policy.get("k", 1.0) * seeds.stay[code], policy.get("variance", CARRY_VARIANCE)) if policy["carry"] else None
    return seeds.offset_seed(code) if policy["kinds"] else None


def losses(history: Sequence[GroupSeason], gender: str, season: int, policy: Dict[str, Any]) -> List[Tuple[int, float]]:
    """``[(games played by the less known of the two teams, log loss)]`` of every game of the regular leagues of ``gender`` in ``season``, in a fixed order."""
    rows: List[Tuple[int, float]] = []
    for level in sorted({g.level for g in history if g.gender == gender and g.season == season}):
        seeds = seeds_for(history, gender, level, season)
        for group in (g for g in history if g.gender == gender and g.season == season and g.level == level):
            ratings, played = TeamRatings(), defaultdict(int)
            for game in group.games:
                for team, code in ((game.home, game.home_code), (game.away, game.away_code)):
                    seed = _seed(seeds, str(code), policy) if code else None
                    if seed:
                        ratings.seed(team, *seed)
                mu = ratings.rating(game.home) - ratings.rating(game.away) + HOME[gender] * 0.7
                p = min(max(_phi(mu / SIGMA[gender]), 1e-12), 1 - 1e-12)
                y = 1.0 if game.home_points > game.away_points else (0.0 if game.home_points < game.away_points else 0.5)
                rows.append((min(played[game.home], played[game.away]), -(y * math.log(p) + (1 - y) * math.log(1 - p))))
                ratings.update(game.home, game.away, game.home_points - game.away_points)
                if policy.get("recenter"):
                    known = ratings.known()
                    centre = sum(known.values()) / len(known)
                    for team in known:
                        ratings._mean[team] -= centre
                played[game.home] += 1
                played[game.away] += 1
    return rows


def bootstrap(a: Sequence[float], b: Sequence[float], resamples: int = 400) -> Tuple[float, float, float]:
    """Mean of ``a - b`` (positive: ``b`` forecasts better) with the 95 % interval of a paired bootstrap, seeded."""
    gains = [x - y for x, y in zip(a, b)]
    mean = sum(gains) / len(gains)
    rnd = random.Random(1168)
    means = sorted(sum(gains[rnd.randrange(len(gains))] for _ in gains) / len(gains) for _ in range(resamples))
    return mean, means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]


def table(history: Sequence[GroupSeason], seasons: Sequence[int]) -> str:
    out: List[str] = []
    for gender in ("M", "F"):
        results = {name: [row for s in seasons for row in losses(history, gender, s, policy)] for name, policy in POLICIES.items()}
        base = results["carry"]
        out += [f"## {gender}: {len(base)} games, seasons {list(seasons)} (loss, and the gain over `carry` with its 95 % interval)", "", "| policy | " + " | ".join(name for name, _ in BUCKETS) + " |", "|---|" + "---|" * len(BUCKETS)]
        for name in POLICIES:
            cells = []
            for _, pick in BUCKETS:
                idx = [i for i, (n, _) in enumerate(base) if pick(n)]
                if not idx:
                    cells.append("no games")
                    continue
                mean, low, high = bootstrap([base[i][1] for i in idx], [results[name][i][1] for i in idx])
                cells.append(f"{sum(results[name][i][1] for i in idx) / len(idx):.4f} ({mean:+.4f} [{low:+.4f}, {high:+.4f}])")
            out.append(f"| {name} | " + " | ".join(cells) + " |")
        out.append("")
    return "\n".join(out)


def main(argv: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Compare the ways of starting the ratings of a season, over the archive")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--seasons", type=int, nargs="+", default=[2023, 2024, 2025], help="the year each season starts in (2025: 2025/26)")
    args = parser.parse_args(argv)
    print(table(load_archive(args.archive), args.seasons))
    return 0


if __name__ == "__main__":
    sys.exit(main())
