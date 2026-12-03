"""The memory of the tests of the publication (#1148, ``tests/web_data_memo.py``): the same games give the answer already computed, other games never do."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

from src.local_data import web_data  # noqa: E402
from tests.test_local_web_data import FEB, handler  # noqa: E402,F401  (fixture: installs the memory)


def _rows(handler):
    return web_data.export_collection(handler.connection.client["BASKETBALL"][FEB], FEB)


def test_the_same_games_answer_from_memory_with_a_copy_nobody_can_spoil(handler):
    first = _rows(handler)
    first["games"] = -1                                       # a test that edits what it got must not change what the next one gets
    assert _rows(handler)["games"] != -1


def test_a_changed_game_never_gets_the_rows_of_the_games_before_it(handler):
    before = _rows(handler)
    col = handler.connection.client["BASKETBALL"][FEB]
    doc = copy.deepcopy(col.find_one({}))
    col.delete_one({"_id": doc["_id"]})
    assert _rows(handler)["games"] == before["games"] - 1
