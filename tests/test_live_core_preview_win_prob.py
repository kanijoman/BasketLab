"""#1298: the win probability is there before the first document (FBCYL only has data once the match is on), from the prior of the package alone."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_live_prep_fbcyl_pace import _stored_game  # noqa: E402

from src.live_core.session import LiveSession  # noqa: E402
from src.live_prep.game_sources import FBCYL  # noqa: E402
from src.live_prep.package_builder import SeasonAccumulator  # noqa: E402


def _package(match=True):
    stored, _ = _stored_game()
    doc = FBCYL.adapt(stored)
    acc = SeasonAccumulator()
    acc.add_game(doc)
    own, rival = list(acc.players)
    meta = {"match": {"home": {"id": own, "name": "A"}, "away": {"id": rival, "name": "B"}}} if match else None
    return acc.to_package("C", "2026", own, rival, meta, None), own, rival, doc


def test_the_session_meta_carries_the_win_probability_of_the_prior_before_any_document():
    package, _, _, _ = _package()
    preview = LiveSession(package.dumps()).meta["preview_win_prob"]
    assert preview["reliable"] is False
    assert 0 < preview["p"] < 1
    assert (preview["p"] < 0.5) == (package.baselines["net_rtg_prior"] < 0)     # the home team (own here) with a worse prior is the underdog


def test_a_package_that_does_not_say_who_plays_at_home_still_has_a_preview():
    package, _, _, _ = _package(match=False)
    assert LiveSession(package.dumps()).meta["preview_win_prob"]["p"] > 0


def test_asking_for_the_preview_does_not_touch_the_match():
    package, _, _, doc = _package()
    asked = LiveSession(package.dumps())
    assert asked.meta["preview_win_prob"]
    fresh = LiveSession(package.dumps())
    assert asked.update(doc)["analysis"]["win_prob"] == fresh.update(doc)["analysis"]["win_prob"]

