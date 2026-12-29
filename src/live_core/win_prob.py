"""Live win probability (issue #254).

The final margin is modelled as Normal(margin now + mu * possessions left / 100, sd^2 * fraction of the game left):
``mu`` is the expected net rating per 100 possessions for the rest of the game, ``sd`` the spread of a whole game's
margin. P(win) = Phi(mean / sd). ``mu`` blends the pre-game prior (the matchup's net rating from the package plus home
court) with what the game shows (the Four Factors' expected net rating), the latter weighted by the possessions played
against ``wp_n0``.

What is left (``clock.seconds_to_play``) is the rest of the 40 minutes; in an overtime, the rest of that period; with the
clock at zero, a whole overtime if the score is level and nothing if somebody won (p is 1 or 0).

In the last two minutes, of the game or of an overtime (``wp_end_s``, #1446), a possession decides: the mean counts who
has the ball (``snapshot.ball``) and the free throws that wait, the spread has a term of its own, and a tie is worth what
the overtime it brings: P(win) = P(ahead) + P(tie) * P(win the overtime). With the clock at zero and free throws to come
there is no curve: it is the sum of what can happen with each one.
Everything is O(1) and standard library only.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .config import RuleConfig
from .four_factors import WEIGHTS, points_per_unit, side_of
from .pace import DEFAULT_PACE
from .clock import GAME_SECONDS, OVERTIME_LENGTH, game_length, seconds_to_play


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class WinProbabilityModel:
    def __init__(self, own_team_id: Optional[str], rival_team_id: Optional[str],
                 baselines: Optional[Dict[str, Any]] = None, config: Optional[RuleConfig] = None) -> None:
        self._own, self._rival = own_team_id, rival_team_id
        self._base = baselines or {}
        self._cfg = config or RuleConfig()

    def _prior_net(self, snap: Dict[str, Any]) -> float:
        """Pre-game expectation per 100 possessions: matchup strength plus home court (zero when nobody is local)."""
        home = snap.get("home_id")
        court = self._cfg.wp_home_adv if home == self._own else -self._cfg.wp_home_adv if home == self._rival else 0.0
        return float(self._base.get("net_rtg_prior", 0.0)) + court

    def _state(self, snap: Dict[str, Any], four_factors: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        score = snap.get("score") or {}
        if self._own not in score or self._rival not in score:
            return None
        margin = score[self._own] - score[self._rival]
        waiting = (snap.get("ball") or {}).get("free_throws")
        shots_at_the_buzzer = bool(waiting) and snap["elapsed"] >= game_length(snap.get("period") or 1)
        left = 0 if shots_at_the_buzzer else seconds_to_play(snap)      # they decide: there is no overtime until they are thrown
        fraction = left / GAME_SECONDS
        ff = four_factors or {}
        played = float(ff.get("possessions", 0.0))
        weight = played / (played + self._cfg.wp_n0) if played + self._cfg.wp_n0 else 0.0
        mu = weight * float(ff.get("expected_net_rtg", 0.0)) + (1 - weight) * self._prior_net(snap)
        pace = float((ff.get("projection") or {}).get("pace40") or self._base.get("pace_per_40") or DEFAULT_PACE)
        poss_left = (ff.get("projection") or {}).get("poss_remaining")
        if poss_left is None or not left:
            poss_left = pace * fraction
        points, variance = self._end(snap, left) if left <= self._cfg.wp_end_s else (0.0, 0.0)
        overtime = self._overtime(mu, pace) if left <= self._cfg.wp_end_s else None
        return {"margin": margin, "mu": mu, "poss_left": poss_left, "mean": margin + mu * poss_left / 100 + points,
                "sd": math.sqrt(self._cfg.wp_sigma ** 2 * fraction + variance), "reliable": bool(ff.get("reliable", False)),
                "overtime": overtime, "settled": self._on_the_line(margin, waiting, overtime) if shots_at_the_buzzer else None}

    def _end(self, snap: Dict[str, Any], left: int) -> Tuple[float, float]:
        """What the last two minutes add to the margin to come: points (the ball and the free throws that wait) and variance (#1446)."""
        cfg, ball, sign = self._cfg, snap.get("ball") or {}, {self._own: 1, self._rival: -1}
        waiting = ball.get("free_throws") or {}
        time_to_play = min(1.0, left / max(1, cfg.wp_end_fade_s))
        with_the_ball = sign.get(ball.get("then") if waiting else ball.get("team_id"), 0)
        shots = sum(sign.get(team, 0) * count for team, count in waiting.items())
        return (cfg.wp_ball_pts * time_to_play * with_the_ball + cfg.wp_ft_pct * shots,
                cfg.wp_end_sd ** 2 * time_to_play + cfg.wp_ft_pct * (1 - cfg.wp_ft_pct) * sum(waiting.values()))

    def _on_the_line(self, margin: int, waiting: Dict[str, int], overtime: float) -> float:
        """The probability of winning when only the free throws that wait are left: each one goes in or not, and level is an overtime."""
        ours, theirs = ([math.comb(n, made) * self._cfg.wp_ft_pct ** made * (1 - self._cfg.wp_ft_pct) ** (n - made) for made in range(n + 1)]
                        for n in (waiting.get(self._own, 0), waiting.get(self._rival, 0)))
        return sum(p * q * (1.0 if margin + own > rival else overtime if margin + own == rival else 0.0)
                   for own, p in enumerate(ours) for rival, q in enumerate(theirs))

    def _overtime(self, mu: float, pace: float) -> float:
        """The probability of winning an overtime that starts level."""
        fraction = OVERTIME_LENGTH / GAME_SECONDS
        return phi(mu * pace * fraction / 100 / (self._cfg.wp_sigma * math.sqrt(fraction)))

    @staticmethod
    def _p(st: Dict[str, Any], more: float = 0.0, spread: float = 1.0) -> float:
        """The probability of winning in a state, with ``more`` points for the rest of the game or its spread multiplied."""
        if st["settled"] is not None:                                   # nothing else can change it
            return st["settled"]
        mean, sd = st["mean"] + more, st["sd"] * spread
        if sd <= 0:
            return 1.0 if st["margin"] > 0 else 0.0 if st["margin"] < 0 else 0.5
        if st["overtime"] is None:
            return phi(mean / sd)
        ahead, not_behind = phi((mean - 0.5) / sd), phi((mean + 0.5) / sd)
        return ahead + (not_behind - ahead) * st["overtime"]

    def evaluate(self, snap: Dict[str, Any], four_factors: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        st = self._state(snap, four_factors)
        if st is None:
            return None
        return {"p": round(self._p(st), 4), "projected_margin": round(st["mean"], 2), "sd": round(st["sd"], 2),
                "poss_remaining": round(st["poss_left"], 1), "mu_per_100": round(st["mu"], 3), "reliable": st["reliable"]}

    def levers(self, snap: Dict[str, Any], four_factors: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Where the game is being lost and what can still be won there (issues #256 and #1447); nothing until the game is reliable.

        First the Four Factors, by the points each one has cost against the usual level of the matchup (``cost_pts``, the package prior), from ``lever_min_cost_pts``. What it is worth
        to correct it (``gain_pts``, ``gain`` of probability) is only the part of that deviation that lasts. Then the pace, if it is worth ``wp_lever_min_gain``.
        """
        st = self._state(snap, four_factors)
        if st is None or not st["reliable"] or not four_factors or "diffs" not in four_factors:
            return []
        base = self._p(st)
        pace = self._pace_row(st, base)
        rows = sorted(self._factor_rows(snap, four_factors, st, base), key=lambda r: -r["cost_pts"])
        rows += [pace] if pace and pace["gain"] >= self._cfg.wp_lever_min_gain else []
        return [{**r, "gain": round(r["gain"], 4), "gain_pts": round(r["gain_pts"], 2)} for r in rows]

    def _factor_rows(self, snap: Dict[str, Any], four_factors: Dict[str, Any], st: Dict[str, Any], base: float) -> List[Dict[str, Any]]:
        cfg, played = self._cfg, four_factors["possessions"]
        n0 = {"efg": cfg.wp_lever_n0_efg, "tov": cfg.wp_lever_n0_tov, "orb": cfg.wp_lever_n0_orb}
        usual, per_unit = self._base.get("four_factors_prior") or {}, points_per_unit(snap["teams"][self._own]["stats"])
        rows: List[Dict[str, Any]] = []
        for factor in (f for f in WEIGHTS if f not in four_factors.get("missing", ())):
            cost = round(per_unit[factor] * (usual.get(factor, 0.0) - four_factors["diffs"][factor]) * played / 100, 1)
            if cost < cfg.lever_min_cost_pts:
                continue
            points = cost * st["poss_left"] / (played + n0[factor]) if factor in n0 else 0.0
            side = side_of(four_factors.get("sides"), factor)
            rows.append({"id": factor, "cost_pts": cost, "gain": self._p(st, points) - base, "gain_pts": points, **({"side": side} if side else {})})
        return rows

    def _pace_row(self, st: Dict[str, Any], base: float) -> Optional[Dict[str, Any]]:
        """The pace lever (#401): who is behind gains from more possessions, who is ahead from fewer. The score decides alone: what the pace of the last minutes gave does not tell the next ones (#1448)."""
        if st["mean"] == 0:
            return None
        up = st["mean"] < 0
        factor = 1 + self._cfg.wp_pace_change if up else 1 - self._cfg.wp_pace_change
        points = st["mu"] * st["poss_left"] * (factor - 1) / 100
        return {"id": "pace", "direction": "up" if up else "down", "gain": self._p(st, points, math.sqrt(factor)) - base, "gain_pts": points}
