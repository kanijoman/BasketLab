"""The list «revisar posición» of the coverage report (#1316, decision of 11/12/2026): internal worklist for the staff, NEVER shown to a club.

FEB leaves the position to the club. The role of a player (z-scores of his competition) lies on ONE axis, interior to exterior (rebounds, blocks and 2-point shots up; assists and 3-point shots down), and
the declared position follows it (Spearman 0.76 over 8,648 published rows). The list names the persons whose declared position is TWO OR MORE steps of the scale Base-Escolta-Alero-Ala-pivot-Pivot away from
where their role puts them: 2.6 % of the rows (24 persons of the last season) and 40 % of them again the next season, against 2.5 % for anybody. One step is the variety of profiles and never fires; a decision of
the staff on the position (``bio_trust`` ``staff``) leaves the list. The population is built here with the shape the exporter gives the rows; ``test_a_real_publication_...`` runs the real chain."""
import random

import pytest

from src.market.bio_coverage import coverage_report, dump_report
from src.market.position_review import MIN_FIT_ROWS, STEPS, position_review

POSITIONS = ("Base", "Escolta", "Alero", "Ala-Pívot", "Pívot")


def _role(k, noise=0.0):
    """The role of a player of position index ``k`` (0 guard .. 4 centre): the interior dimensions rise with it, the exterior ones fall."""
    inner = (k - 2) * 0.8 + noise
    outer = (2 - k) * 0.7 - noise
    return {"orb40": inner, "drb40": inner, "blk40": inner, "fg2a40": inner, "ast40": outer, "fg3a40": outer, "usage40": 0.0}


def _row(person, k, season="2026", noise=0.0, minutes=3000, **over):
    return {"person_id": person, "team_id": "1", "full_name": f"NOMBRE {person}", "position": POSITIONS[k], "eligible": True, "role": _role(k, noise), "minutes": minutes,
            "bio_trust": {"position": "declared"}, **over}


@pytest.fixture(scope="module")
def population():
    rng = random.Random(11)
    return [_row(f"feb:{i}", i % 5, noise=rng.uniform(-0.4, 0.4)) for i in range(MIN_FIT_ROWS * 2)]


def _review(population, *extra, **kw):
    return position_review({"LF2|2026": [*population, *extra]}, **kw)


class TestTheList:
    def test_a_player_two_steps_from_where_his_role_puts_him_is_listed_with_both_positions(self, population):
        review = _review(population, _row("feb:9001", 1, role=_role(4), minutes=1800))                    # declared Escolta, plays like a Pivot
        (entry,) = review["persons"]
        assert entry["person_id"] == "feb:9001" and entry["declared"] == "Escolta" and entry["plays_like"] == "Pívot" and entry["steps"] >= STEPS
        assert entry["minutes"] == 1800 and entry["competition"] == "LF2|2026" and entry["name"] == "NOMBRE feb:9001"

    def test_one_step_is_the_variety_of_profiles_and_never_fires(self, population):
        assert _review(population, _row("feb:9001", 3, role=_role(4)), _row("feb:9002", 0, role=_role(1)))["persons"] == []

    def test_the_direction_does_not_matter(self, population):
        review = _review(population, _row("feb:9001", 4, role=_role(1)))                                  # declared Pivot, plays like an Escolta
        assert [(e["person_id"], e["declared"], e["plays_like"]) for e in review["persons"]] == [("feb:9001", "Pívot", "Escolta")]

    def test_the_regular_population_has_no_outlier_by_construction(self, population):
        assert _review(population)["persons"] == []

    def test_a_position_the_staff_decided_leaves_the_list(self, population):
        outlier = _row("feb:9001", 1, role=_role(4), bio_trust={"position": "staff"})
        assert _review(population, outlier)["persons"] == []

    @pytest.mark.parametrize("over", [{"eligible": False}, {"role": None}, {"position": None}, {"position": "Entrenador"}])
    def test_rows_that_cannot_be_judged_are_ignored(self, population, over):
        assert _review(population, _row("feb:9001", 1, **{"role": _role(4), **over}))["persons"] == []


class TestThePerson:
    def test_a_fbcyl_row_linked_to_a_feb_person_counts_under_that_person_with_one_entry(self, population):
        rows = {"LF2|2026": [*population, _row("feb:9001", 1, role=_role(4), minutes=1000)], "FB|2026": [_row("fbcyl:x", 1, role=_role(4), linked_to="feb:9001", minutes=500)]}
        (entry,) = position_review(rows)["persons"]
        assert entry["person_id"] == "feb:9001" and entry["minutes"] == 1000                           # the row with most minutes of the latest season speaks for him

    def test_the_latest_season_speaks_a_person_who_is_fine_now_is_not_listed_and_one_who_is_not_now_is(self, population):
        outlier_then, fine_now = _row("feb:9001", 1, season="2025", role=_role(4)), _row("feb:9001", 1)
        assert position_review({"LF2|2025": [outlier_then], "LF2|2026": [*population, fine_now]})["persons"] == []
        fine_then, outlier_now = _row("feb:9001", 1, season="2025"), _row("feb:9001", 1, role=_role(4))
        (entry,) = position_review({"LF2|2025": [fine_then], "LF2|2026": [*population, outlier_now]})["persons"]
        assert (entry["person_id"], entry["competition"]) == ("feb:9001", "LF2|2026")

    def test_the_list_is_ordered_by_minutes_then_id_and_the_limit_cuts_it(self, population):
        extra = [_row(f"feb:90{i}", 1, role=_role(4), minutes=m) for i, m in ((3, 500), (1, 900), (2, 900))]
        assert [e["person_id"] for e in _review(population, *extra)["persons"]] == ["feb:901", "feb:902", "feb:903"]
        assert [e["person_id"] for e in _review(population, *extra, limit=2)["persons"]] == ["feb:901", "feb:902"]


class TestTheFit:
    def test_a_small_publication_has_no_list_because_its_fit_would_not_mean_anything(self):
        few = [_row(f"feb:{i}", i % 5) for i in range(MIN_FIT_ROWS - 2)]
        review = position_review({"k": [*few, _row("feb:9001", 1, role=_role(4))]})
        assert review["persons"] == [] and review["rows"] == MIN_FIT_ROWS - 1

    def test_the_answer_does_not_depend_on_the_order_of_the_rows_and_has_no_timestamp(self, population):
        extra = [_row("feb:9001", 1, role=_role(4)), _row("feb:9002", 4, role=_role(1))]
        shuffled = list(population)
        random.Random(5).shuffle(shuffled)
        a = dump_report(coverage_report({"k": [*population, *extra]}))
        b = dump_report(coverage_report({"k": [*extra[::-1], *shuffled]}))
        assert a == b and "time" not in a

    def test_the_report_carries_it_under_position_review_and_an_empty_publication_does_not_break(self, population):
        assert coverage_report({"k": [*population, _row("feb:9001", 1, role=_role(4))]})["position_review"]["persons"][0]["person_id"] == "feb:9001"
        assert coverage_report({})["position_review"] == {"steps": STEPS, "rows": 0, "persons": []}


def test_a_real_publication_runs_through_without_listing_anybody_for_lack_of_a_fit():
    """The test league is tiny (nobody has the minutes to be eligible): the chain of the exporter runs and the list is empty, not an error."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from db_helpers import new_mock_db
    from local_vectors.games import build_games
    from src.local_data.export import export_collection
    from src.market.profile import add_profiles
    from src.market.season_rows import attach_bio, season_player_rows

    collection = new_mock_db("LEAGUE")["LEAGUE"]
    collection.insert_many(build_games())
    rows = add_profiles(attach_bio(season_player_rows([("g", export_collection(collection, "LEAGUE"))]), [], "2025"))
    assert coverage_report({"LF2|2025": rows})["position_review"]["persons"] == []


class TestCodeRabbitOn1318:
    def test_a_recent_season_that_cannot_be_judged_hides_the_discrepancy_of_the_older_one(self, population):
        """The latest season of a person speaks even when it has too few minutes to be eligible: the old discrepancy is not today's."""
        old = _row("feb:9001", 1, season="2025", role=_role(4))
        recent = _row("feb:9001", 1, eligible=False, role=None, minutes=60)
        assert position_review({"LF2|2025": [old], "LF2|2026": [*population, recent]})["persons"] == []
        assert [e["person_id"] for e in position_review({"LF2|2025": [old], "LF2|2026": [*population]})["persons"]] == ["feb:9001"]

    def test_two_rows_of_a_transfer_with_the_same_minutes_give_the_same_answer_in_any_order(self, population):
        a, b = _row("feb:9001", 1, role=_role(4), team_id="A"), _row("feb:9001", 1, team_id="B")
        one = position_review({"LF2|2026": [*population, a, b]})
        two = position_review({"LF2|2026": [*population, b, a]})
        assert one == two

    def test_the_line_is_clamped_to_the_scale_before_the_distance(self, population):
        extreme = {"orb40": 10, "drb40": 10, "blk40": 10, "fg2a40": 10, "ast40": -10, "fg3a40": -10, "usage40": 0}
        assert _review(population, _row("feb:9001", 4, role=extreme))["persons"] == []                       # a Pivot who plays far beyond a Pivot is a Pivot
        (entry,) = _review(population, _row("feb:9002", 0, role=extreme))["persons"]
        assert (entry["declared"], entry["plays_like"], entry["steps"]) == ("Base", "Pívot", 4.0)
