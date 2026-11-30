"""A field the source does not give is ``None``, not 0 (#1132, audit of 26/11/2026).

The rows of players used ``$ifNull: [field, "0"]`` for everything, so every ACB, FIBA, NCAA and Euroleague player showed a plus-minus of 0 (no external converter writes ``pllss``) and every NCAA
player a ``rf`` and a ``val`` of 0 (their box leaves them ``None``): «sin dato» read as a real zero in the table, the quartiles and Talent. A real NCAA game goes through the real converter and
the real export; a FEB game, which does carry all three, keeps its figures (a real 0 stays a 0).
"""
import sys
from pathlib import Path

from db_helpers import new_mock_db
from ncaa_helpers import fixture

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import games  # noqa: E402

from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.local_data.export import export_collection

ENTRY = {"competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "gender": "M"}
COLLECTION = "NCAA_D1_Men_2025_MAC"
MISSING = ("pllss", "rf", "val")


def _ncaa_rows():
    db = new_mock_db("BASKETBALL")
    db[COLLECTION].insert_one({**to_canonical(parse_summary(fixture("game_mens_401829197")), ENTRY, {}), "_reliable": True})
    return export_collection(db[COLLECTION], COLLECTION)["player_rows"]


def test_what_ncaa_does_not_give_is_none_not_zero_regression():
    rows = _ncaa_rows()

    assert rows
    for field in MISSING:
        assert [r[field] for r in rows if r[field] is not None] == [], field            # no player has an invented figure


def test_what_ncaa_does_give_is_kept_as_a_number():
    rows = _ncaa_rows()

    assert sum(r["pts"] for r in rows) > 0 and all(isinstance(r["pts"], int) for r in rows)
    assert any(r["rt"] > 0 for r in rows) and all(r["minutes"] > 0 for r in rows)


def test_a_feb_game_keeps_all_its_figures_and_a_real_zero_stays_a_zero():
    db = new_mock_db("BASKETBALL")
    db["L_F_-2_2025_2026_Liga_Regular_B"].insert_many(games.build_games())
    rows = export_collection(db["L_F_-2_2025_2026_Liga_Regular_B"], "L_F_-2_2025_2026_Liga_Regular_B")["player_rows"]

    for field in MISSING:
        assert all(isinstance(r[field], int) for r in rows), field                 # FEB writes them: none is None
    assert any(r["pllss"] == 0 for r in rows) or any(r["rf"] == 0 for r in rows)    # a real zero is still a zero
