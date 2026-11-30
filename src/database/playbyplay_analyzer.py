"""Compatibility re-export module for play-by-play analysis classes.

- database.possession_analyzer -> PossessionAnalyzer

The IN/OUT calculator was retired with #1215 and the court model of ``PlayByPlayAnalyzer`` (``src.pbp.playbyplay_core``) with #1216: who is on court comes from the
replay of the live engine (``src.pbp.onoff_stats``).
"""

from .possession_analyzer import PossessionAnalyzer

__all__ = [
    "PossessionAnalyzer",
]
