"""Shared types for rules and the advice engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import RuleConfig

SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2}


@dataclass(frozen=True)
class Advice:
    key: str                       # identity for dedupe: the same key is not emitted twice
    id: str                        # rule id
    severity: str                  # "critical" | "warning" | "info"
    category: str                  # "faltas" | "rotacion" | "gestion" ...
    message: str                   # Spanish, for the staff
    evidence: Dict[str, Any] = field(default_factory=dict)
    proposal: List[Dict[str, Any]] = field(default_factory=list)
    rearm_s: Optional[int] = None  # None: once; N: may be emitted again after N game-seconds
    confirm: int = 1               # consecutive evaluations the alert must appear in before it is emitted


@dataclass(frozen=True)
class RuleContext:
    own_team_id: str
    rival_team_id: Optional[str]
    config: RuleConfig
    baselines: Dict[str, Dict[str, Any]]   # player id -> season baselines (from the package)
    model: Optional[Any] = None            # FourFactorsModel (None without a rival)
    rival_baselines: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # rival player id -> baselines
    impact_league: Dict[str, float] = field(default_factory=dict)             # league per-40 means
    zone_ref: Dict[str, Any] = field(default_factory=dict)                    # {"rival": {zone: cell}, "league": {...}}
    roster: Dict[str, Dict[str, Any]] = field(default_factory=dict)           # player id -> FEB roster entry (formación...)
    recommender: Optional[Any] = None                                          # Recommender (None without player baselines)
    memory: Dict[str, Any] = field(default_factory=dict)                       # what a rule remembers between evaluations (one per engine)
    said: Dict[str, int] = field(default_factory=dict)                         # key -> second of the alerts the engine HAS SAID (its own record, for reading): a rule does not know which are silenced
    pace: Optional[Any] = None                                                 # PaceModel (None without a perspective)
    team_baselines: Dict[str, Any] = field(default_factory=dict)               # the package's team baselines (paces, three-point rate...)
    win_prob: Optional[Any] = None                                             # WinProbabilityModel (None without a rival)
    lineups: Dict[str, Dict[str, Any]] = field(default_factory=dict)           # quintet key (lineups.lineup_key) -> season row of the package
    basic_season: bool = False                                                 # the package says the scoresheets of this competition are basic (scoresheet.py)
