"""One origin for each convention (#1166): the default pace of a matchup, possessions per 40 minutes when the package does not know it, was a constant in ``win_prob`` and another in
``team_rating``. It lives in ``live_core/pace.py`` and the others import it."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"


def test_the_default_pace_is_defined_once():
    defined = [str(p.relative_to(SRC)) for p in SRC.rglob("*.py") if re.search(r"^DEFAULT_PACE\w*\s*=", p.read_text(encoding="utf-8"), re.M)]
    assert defined == [str(Path("live_core") / "pace.py")]


def test_the_engine_and_the_team_rating_use_the_same_default():
    from src.live_core import pace, win_prob
    from src.live_prep import team_rating

    assert team_rating.DEFAULT_PACE is pace.DEFAULT_PACE is win_prob.DEFAULT_PACE
