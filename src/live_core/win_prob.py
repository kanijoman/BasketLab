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
the overtime it brings: P(win) = P(ahead) + P(tie) * P(win the overtime).
Everything is O(1) and standard library only.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .config import RuleConfig
from .four_factors import WEIGHTS, points_per_unit, side_of
from .pace import DEFAULT_PACE
from .summary_pace import window_pace
from .windows import window_stats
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
        shots_at_the_buzzer = (snap.get("ball") or {}).get("free_throws") and snap["elapsed"] >= game_length(snap.get("period") or 1)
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
        return {"margin": margin, "mu": mu, "poss_left": poss_left, "mean": margin + mu * poss_left / 100 + points,
                "sd": math.sqrt(self._cfg.wp_sigma ** 2 * fraction + variance), "reliable": bool(ff.get("reliable", False)),
                "overtime": self._overtime(mu, pace) if left <= self._cfg.wp_end_s else None}

    def _end(self, snap: Dict[str, Any], left: int) -> Tuple[float, float]:
        """What the last two minutes add to the margin to come: points (the ball and the free throws that wait) and variance (#1446)."""
        cfg, ball, sign = self._cfg, snap.get("ball") or {}, {self._own: 1, self._rival: -1}
        waiting = ball.get("free_throws") or {}
        time_to_play = min(1.0, left / max(1, cfg.wp_end_fade_s))
        with_the_ball = sign.get(ball.get("then") if waiting else ball.get("team_id"), 0)
        shots = sum(sign.get(team, 0) * count for team, count in waiting.items())
        return (cfg.wp_ball_pts * time_to_play * with_the_ball + cfg.wp_ft_pct * shots,
                cfg.wp_end_sd ** 2 * time_to_play + cfg.wp_ft_pct * (1 - cfg.wp_ft_pct) * sum(waiting.values()))

    def _overtime(self, mu: float, pace: float) -> float:
        """The probability of winning an overtime that starts level."""
        fraction = OVERTIME_LENGTH / GAME_SECONDS
        return phi(mu * pace * fraction / 100 / (self._cfg.wp_sigma * math.sqrt(fraction)))

    @staticmethod
    def _p(st: Dict[str, Any], more: float = 0.0, spread: float = 1.0) -> float:
        """The probability of winning in a state, with ``more`` points for the rest of the game or its spread multiplied."""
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
        """What moves the probability in our favour (issue #256), best first; nothing until the game is reliable.

        Per Four Factors factor: if for the rest of the game the differential goes back from what the model expects now
        (shrunk) to the team's usual level (the package prior), it is worth ``gain_pts`` and ``gain`` of probability. Pace:
        who is behind gains from more possessions (more variance), who is ahead from fewer. Gains under
        ``wp_lever_min_gain`` are noise and are not listed.
        """
        st = self._state(snap, four_factors)
        if st is None or not st["reliable"] or not four_factors or "shrunk" not in four_factors:
            return []
        left, base = st["poss_left"], self._p(st)
        prior = self._base.get("four_factors_prior") or {}
        per_unit = points_per_unit(snap["teams"][self._own]["stats"])
        rows: List[Dict[str, Any]] = []
        for factor in (f for f in WEIGHTS if f not in four_factors.get("missing", ())):
            shortfall = prior.get(factor, 0.0) - four_factors["shrunk"][factor]
            if shortfall > 0:
                pts = per_unit[factor] * shortfall * left / 100
                row = {"id": factor, "gain": self._p(st, pts) - base, "gain_pts": pts}
                side = side_of(four_factors.get("sides"), factor)
                rows.append({**row, "side": side} if side else row)
        pace = self._pace_row(snap, st, base)
        if pace:
            rows.append(pace)
        rows = [r for r in rows if r["gain"] >= self._cfg.wp_lever_min_gain]
        return [{**r, "gain": round(r["gain"], 4), "gain_pts": round(r["gain_pts"], 2)} for r in sorted(rows, key=lambda r: -r["gain"])]

    def _recent_pace(self, snap: Dict[str, Any]) -> Optional[Dict[str, float]]:
        """How the pace of the last minutes changed against the game before and what the result of those minutes was (None without enough play)."""
        now, window = int(snap.get("elapsed") or 0), self._cfg.wp_pace_recent_s
        log = snap.get("log") or []
        recent = window_pace(log, self._own, self._rival, now - window, now)
        before = window_pace(log, self._own, self._rival, 0, now - window) if now > window else None
        if recent is None or before is None:
            return None
        mine, theirs = window_stats(log, self._own, now - window, now), window_stats(log, self._rival, now - window, now)
        return {"change": recent - before, "net": mine["pts"] - theirs["pts"], "poss": recent * window / GAME_SECONDS}

    def _pace_row(self, snap: Dict[str, Any], st: Dict[str, Any], base: float) -> Optional[Dict[str, Any]]:
        """The pace lever (#401, #488). If the pace changed in the last minutes with a result, competitive advantage decides: keep (or push) the regime that
        favoured us, leave the one that hurt us. Otherwise the score decides: who is behind gains from more possessions, who is ahead from fewer."""
        cfg, left = self._cfg, st["poss_left"]
        recent = self._recent_pace(snap)
        if recent and abs(recent["change"]) >= cfg.wp_pace_recent_delta and abs(recent["net"]) >= cfg.wp_pace_recent_min_net:
            faster, benefited = recent["change"] > 0, recent["net"] > 0
            up = faster == benefited                      # fast and good, or slow and bad: more pace; fast and bad, or slow and good: less
            local_mu = abs(recent["net"]) / max(recent["poss"], 1.0) * 100        # points per 100 possessions that this regime gave or took
            gain_pts = local_mu * left * cfg.wp_pace_change / 100
            return {"id": "pace", "direction": "up" if up else "down", "gain": self._p(st, gain_pts) - base, "gain_pts": gain_pts,
                    "reason": {"kind": "benefit" if benefited else "harm", "faster": faster, "change": round(recent["change"], 1), "net": recent["net"]}}
        if st["mean"] == 0:
            return None
        up = st["mean"] < 0
        factor = 1 + cfg.wp_pace_change if up else 1 - cfg.wp_pace_change
        points = st["mu"] * left * (factor - 1) / 100
        return {"id": "pace", "direction": "up" if up else "down", "gain": self._p(st, points, math.sqrt(factor)) - base, "gain_pts": points}

    def lever_gains(self, snap: Dict[str, Any], four_factors: Optional[Dict[str, Any]]) -> Dict[str, float]:
        """Lever id -> probability gain, for the alerts' evidence."""
        return {r["id"]: r["gain"] for r in self.levers(snap, four_factors)}
