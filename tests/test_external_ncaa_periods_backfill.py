"""The NCAA men games stored before #1131 have no ``HEADER.PERIODS`` (#1195): they still count 30 minutes and their play-by-play was built as four quarters. The source asks for those, and only those,
again (``refetch_filter``); once rebuilt they carry the scheme and are never asked for again. Real games of the fixtures (men, women, and the same game already converted), over mongomock."""
import copy

from db_helpers import new_mock_db
from ncaa_helpers import fixture

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.external.ncaa_source import NcaaSource

MEN = {"competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "gender": "M"}
WOMEN = {"competition": "D1 Women", "season_value": "2025", "season_label": "2025/2026", "gender": "F"}


def _doc(name, entry, without_periods):
    doc = to_canonical(parse_summary(fixture(name)), entry, {})
    if without_periods:
        doc = copy.deepcopy(doc)
        del doc["HEADER"]["PERIODS"]                                  # as the archive stored it before #1131
    return doc


def _selected(*docs):
    collection = new_mock_db("BASKETBALL")["NCAA_TEST"]
    for doc in docs:
        collection.insert_one(doc)
    return {d["_id"] for d in collection.find(NcaaSource.refetch_filter)}


def test_only_the_men_games_without_the_scheme_are_asked_for_again_regression():
    old_men = _doc("game_mens_401829197", MEN, True)
    old_women = _doc("game_womens_401825641", WOMEN, True)             # four quarters of 10 is what they were stored with: nothing to rebuild
    new_men = _doc("game_mens_ot_401812120", MEN, False)

    assert _selected(old_men, old_women, new_men) == {old_men["_id"]}


def test_a_rebuilt_game_is_not_asked_for_again():
    rebuilt = _doc("game_mens_401829197", MEN, False)

    assert rebuilt["HEADER"]["PERIODS"] == {"regulation": 2, "minutes": 20}
    assert _selected(rebuilt) == set()
