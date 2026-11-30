"""Compatibility re-export module for play-by-play analysis classes.

The classes were split into dedicated modules for maintainability:

- src.pbp.playbyplay_core      -> PlayByPlayAnalyzer
- database.possession_analyzer -> PossessionAnalyzer

The IN/OUT calculator was retired with #1215 (the IN/OUT is ``src.pbp.onoff_stats``).
"""

from src.pbp.playbyplay_core import PlayByPlayAnalyzer
from .possession_analyzer import PossessionAnalyzer

__all__ = [
    "PlayByPlayAnalyzer",
    "PossessionAnalyzer",
]
