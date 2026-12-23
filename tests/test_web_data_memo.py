"""The memory of the tests of the publication (#1148, ``tests/web_data_memo.py``): the same games give the answer already computed, other games never do."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

from src.local_data import web_data  # noqa: E402
from tests.test_local_web_data import FEB, handler  # noqa: E402,F401  (fixture: installs the memory)


def _rows(handler):
    return web_data.export_collection(handler.connection.client["BASKETBALL"][FEB], FEB)


def _count_aggregations(monkeypatch):
    """The aggregations that reach mongomock (the boundary with Mongo), as a list that grows."""
    import mongomock

    seen, real = [], mongomock.collection.Collection.aggregate

    def counting(self, *args, **kwargs):
        seen.append(self.name)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(mongomock.collection.Collection, "aggregate", counting)
    return seen


def test_the_second_identical_question_computes_nothing_and_a_deleted_game_computes_again(handler, monkeypatch):
    _rows(handler)                                            # the first time is the real export
    seen = _count_aggregations(monkeypatch)
    _rows(handler)
    assert seen == []
    col = handler.connection.client["BASKETBALL"][FEB]
    col.delete_one({"_id": col.find_one({})["_id"]})
    col.update_one({}, {"$set": {"seen_by": __name__}})        # games no other test has: the memory lasts the whole process and others delete the same game (#1394)
    _rows(handler)
    assert seen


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
