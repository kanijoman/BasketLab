"""``Web data`` of main failed on 11/12/2026 (``AttributeError: 'NoneType' object has no attribute 'get'`` in ``rotation_service``): a game of the archive carries ``PLAYBYPLAY: None`` (the key is there, with
nothing in it), and the rotations of the whole competition stopped. A game with no play-by-play, whether the key is absent, ``None`` or empty, has none."""
import pytest

from src.services.rotation_service import RotationService


@pytest.mark.parametrize("game", [{}, {"PLAYBYPLAY": None}, {"PLAYBYPLAY": {}}, {"PLAYBYPLAY": {"LINES": None}}, {"PLAYBYPLAY": {"LINES": []}}])
def test_a_game_without_play_by_play_has_none_whatever_the_way_it_is_empty_regression(game):
    assert RotationService._game_has_playbyplay(game, False) is False


def test_a_game_with_lines_has_play_by_play():
    assert RotationService._game_has_playbyplay({"PLAYBYPLAY": {"LINES": [{"num": 1}]}}, False) is True
