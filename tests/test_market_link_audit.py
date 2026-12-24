"""Audit of the identity links (#1315, phase 1 of the business plan): what changed between two runs. A new homonym in the rosters degrades a ``linked`` link to ``review`` and splits a career, and nobody noticed. The
players are the REAL ones of the FIBA fixtures; the rosters are written the way FEB writes them."""
import gzip
import json
import random
from pathlib import Path

import pytest

from src.external.fiba_canonical import to_canonical
from src.external.fiba_page import parse_game
from src.market.identity_link import external_players, link_players
from src.market.link_audit import ALERTS, audit_report, dump_audit, link_changes

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "fiba"


@pytest.fixture(scope="module")
def players():
    return external_players([to_canonical(parse_game(gzip.decompress((FIXTURES / "125809.flight.gz").read_bytes()).decode("utf-8")))])


def _row(player, person_id, **over):
    return {"person_id": f"feb:{person_id}", "name": f"{player['name'].upper()} SEGUNDO", "birth": player["birth"], "season": "2025", "team_id": "1", "nationality": "ESPAÑA", **over}


class TestChanges:
    def test_a_late_homonym_that_degrades_a_link_to_review_is_an_alert(self, players):
        player = players[0]
        before = link_players([_row(player, 1)], [player])
        after = link_players([_row(player, 1), _row(player, 2)], [player])                       # a second person with the same birth and name arrives
        assert (before[0]["status"], after[0]["status"]) == ("linked", "review")
        (change,) = link_changes({"links": before}, {"links": after})
        assert change["change"] == "degraded" and change["before"] == {"status": "linked", "feb": "feb:1"} and change["after"] == {"status": "review", "feb": None}
        assert change["change"] in ALERTS

    def test_a_link_that_moves_to_another_person_is_an_alert_and_a_review_that_gets_linked_is_not(self, players):
        player = players[0]
        one, two = link_players([_row(player, 1)], [player]), link_players([_row(player, 2)], [player])
        (moved,) = link_changes({"links": one}, {"links": two})
        assert moved["change"] == "relinked" and moved["change"] in ALERTS
        review = link_players([_row(player, 1), _row(player, 2)], [player])
        (better,) = link_changes({"links": review}, {"links": one})
        assert better["change"] == "linked" and better["change"] not in ALERTS

    def test_new_and_disappeared_links_are_told_and_an_unchanged_one_is_not(self, players):
        a, b = players[0], players[1]
        old, new = link_players([_row(a, 1)], [a]), link_players([_row(a, 1), _row(b, 2)], [a, b])
        assert [(c["external"], c["change"]) for c in link_changes({"links": old}, {"links": new})] == [(new[1]["external"], "appeared")]
        assert [(c["external"], c["change"]) for c in link_changes({"links": new}, {"links": old})] == [(new[1]["external"], "disappeared")]
        assert link_changes({"links": old}, {"links": old}) == []

    @pytest.mark.parametrize("previous", [None, {}, {"links": []}])
    def test_no_previous_run_is_no_changes_never_a_wall_of_new_links(self, players, previous):
        assert link_changes(previous, {"links": link_players([_row(players[0], 1)], [players[0]])}) == []

    def test_the_order_of_the_links_does_not_change_the_answer(self, players):
        rows = [_row(p, i) for i, p in enumerate(players[:6], 1)]
        old, new = link_players(rows, players[:6]), link_players(rows[:3], players[:6])
        shuffled = list(old)
        random.Random(3).shuffle(shuffled)
        assert link_changes({"links": shuffled}, {"links": new}) == link_changes({"links": old}, {"links": list(reversed(new))})


class TestReport:
    def test_the_report_has_the_alerts_and_what_happened_to_the_decisions_with_no_timestamp(self, players):
        player = players[0]
        before = link_players([_row(player, 1)], [player])
        after = link_players([_row(player, 1), _row(player, 2)], [player])
        gone = {"external": "fiba:0", "feb": "feb:1", "status": "linked"}
        report = audit_report("fiba", link_changes({"links": before}, {"links": after}), {"applied": [], "orphans": [gone]})
        assert report["source"] == "fiba" and report["alerts"] == 1 and report["decisions"]["orphans"] == [gone]
        text = dump_audit(report)
        assert text.endswith("\n") and "time" not in text and json.loads(text) == report
        assert dump_audit(audit_report("fiba", [], {"applied": [], "orphans": []}))
