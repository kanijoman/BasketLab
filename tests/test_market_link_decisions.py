"""Decisions of the staff on the identity links (#1315, phase 1 of the business plan, no screen): ``decisions/links.json`` of the external archive, per (source, external id, FEB id).

Applied AFTER the automatic links (the staff always wins), with an explicit ``rejected`` (a wrong automatic link goes back to ``review`` and the rejected person leaves its candidates) and reported as an orphan
when the link or the person no longer exists. The players are the REAL ones of the FIBA fixtures and the roster rows are written the way FEB writes them."""
import gzip
import json
from pathlib import Path

import pytest

from src.external.fiba_canonical import to_canonical
from src.external.fiba_page import parse_game
from src.market.identity_link import external_players, link_players
from src.market.link_decisions import apply_link_decisions, dump_link_decisions, read_link_decisions

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "fiba"


@pytest.fixture(scope="module")
def players():
    return external_players([to_canonical(parse_game(gzip.decompress((FIXTURES / "125809.flight.gz").read_bytes()).decode("utf-8")))])


def _row(player, person_id, name=None):
    return {"person_id": f"feb:{person_id}", "name": name or f"{player['name'].upper()} SEGUNDO", "birth": player["birth"], "season": "2025", "team_id": "1", "nationality": "ESPAÑA"}


@pytest.fixture()
def world(players):
    """Two players linked automatically to feb:1001 and feb:1002 (and nobody else on the roster)."""
    two = players[:2]
    rows = [_row(two[0], 1001), _row(two[1], 1002)]
    links = link_players(rows, two)
    assert [l["status"] for l in links] == ["linked", "linked"]
    return links, {"feb:1001", "feb:1002", "feb:1003"}, two


def _d(external, feb, status="rejected", reason="Es otra persona", by="staff", source="fiba", **extra):
    return {"source": source, "external": external, "feb": feb, "status": status, "reason": reason, "by": by, **extra}


def _write(tmp_path, *entries):
    (tmp_path / "decisions").mkdir(exist_ok=True)
    (tmp_path / "decisions" / "links.json").write_text(json.dumps({"format": 1, "decisions": list(entries)}), encoding="utf-8")
    return tmp_path


class TestApply:
    def test_a_rejected_link_goes_back_to_the_queue_with_the_name_the_staff_needs_regression(self, world):
        """The queue (#980) shows who waits: a link the staff rejects was ``linked``, and it keeps the name of the player that the queue needs."""
        links, known, two = world
        out, _ = apply_link_decisions(links, [_d(two[0]["id"], "feb:1001")], "fiba", known)
        assert out[0]["status"] == "review" and out[0]["name"] == two[0]["name"]

    def test_a_rejection_sends_the_automatic_link_back_to_review_without_the_rejected_person(self, world):
        links, known, two = world
        wrong = links[0]
        out, outcome = apply_link_decisions(links, [_d(wrong["external"], wrong["feb"])], "fiba", known)
        changed = next(l for l in out if l["external"] == wrong["external"])
        assert changed["status"] == "review" and changed["feb"] is None and wrong["feb"] not in {c["feb"] for c in changed.get("candidates", [])}
        assert outcome["applied"] == [{"external": wrong["external"], "feb": wrong["feb"], "status": "rejected"}]
        assert next(l for l in out if l["external"] == links[1]["external"]) == links[1]          # the other one is untouched

    @pytest.fixture(params=[(1001, 1002), (1002, 1001)], ids=["the linked one first", "the other one first"])
    def with_another(self, request, players):
        """``(link, who is linked, the other person the rule saw)``: one has the name of the player and the other a word of it, with the same country and birth. In both orders of the ids, which is the one of the decisions."""
        she, other = request.param
        rows = [_row(players[0], she), {**_row(players[0], other, name=f"{players[0]['name'].upper().split()[0]} OTRO APELLIDO"), "nationality": "AUSTRIA"}]
        (link,) = link_players(rows, players[:1])
        assert (link["status"], link["feb"]) == ("linked", f"feb:{she}")
        return link, f"feb:{she}", f"feb:{other}"

    def test_a_rejected_link_leaves_the_player_with_the_others_the_rule_saw_regression(self, with_another):
        """#1418: he was left with nobody, out of the queue, and no screen could say who he is."""
        link, she, other = with_another
        ((out,), outcome) = apply_link_decisions([link], [_d(link["external"], she)], "fiba", {she, other})
        assert (out["status"], out["feb"], out["shared"], [c["feb"] for c in out["candidates"]]) == ("review", None, [], [other])
        assert outcome == {"applied": [{"external": link["external"], "feb": she, "status": "rejected"}], "orphans": []}

    def test_a_rejection_of_the_other_one_leaves_the_link_where_it_was_and_of_both_leaves_nobody(self, with_another):
        link, she, other = with_another
        ((still,), _) = apply_link_decisions([link], [_d(link["external"], other)], "fiba", {she, other})
        assert (still["status"], still["feb"], still["candidates"]) == ("linked", she, [])
        ((nobody,), outcome) = apply_link_decisions([link], [_d(link["external"], she), _d(link["external"], other)], "fiba", {she, other})
        assert (nobody["status"], nobody["feb"], nobody["candidates"]) == ("review", None, []) and len(outcome["applied"]) == 2

    def test_a_link_of_the_staff_has_no_others(self, with_another):
        link, she, other = with_another
        ((out,), _) = apply_link_decisions([link], [_d(link["external"], other, status="linked")], "fiba", {she, other})
        assert (out["status"], out["feb"]) == ("linked", other) and "candidates" not in out

    def test_a_staff_link_wins_over_the_automatic_result_and_says_so(self, world):
        links, known, _ = world
        out, outcome = apply_link_decisions(links, [_d(links[0]["external"], "feb:1003", status="linked", reason="Mismo jugador, apellido compuesto")], "fiba", known)
        changed = next(l for l in out if l["external"] == links[0]["external"])
        assert (changed["status"], changed["feb"], changed["method"]) == ("linked", "feb:1003", "staff")
        assert outcome["applied"][0]["status"] == "linked"

    def test_a_staff_link_also_resolves_a_review(self, players):
        player = players[0]
        rows = [_row(player, 2001), _row(player, 2002)]                                           # two candidates with the same birth and name
        (review,) = link_players(rows, [player])
        assert review["status"] == "review"
        out, _ = apply_link_decisions([review], [_d(review["external"], "feb:2002", status="linked", reason="Por el dorsal")], "fiba", {"feb:2001", "feb:2002"})
        assert (out[0]["status"], out[0]["feb"]) == ("linked", "feb:2002")

    def test_a_rejection_of_a_review_candidate_removes_it_from_the_candidates(self, players):
        player = players[0]
        (review,) = link_players([_row(player, 2001), _row(player, 2002)], [player])
        out, _ = apply_link_decisions([review], [_d(review["external"], "feb:2001")], "fiba", {"feb:2001", "feb:2002"})
        assert out[0]["status"] == "review" and [c["feb"] for c in out[0]["candidates"]] == ["feb:2002"]

    def test_the_decisions_of_another_source_are_not_applied(self, world):
        links, known, _ = world
        out, outcome = apply_link_decisions(links, [_d(links[0]["external"], links[0]["feb"], source="acb")], "fiba", known)
        assert out == links and outcome == {"applied": [], "orphans": []}

    def test_a_decision_on_a_link_that_is_gone_or_a_person_that_is_gone_is_an_orphan_and_changes_nothing(self, world):
        links, known, _ = world
        entries = [_d("fiba:nobody", "feb:1001"), _d(links[0]["external"], "feb:9999", status="linked")]
        out, outcome = apply_link_decisions(links, entries, "fiba", known)
        assert out == links and not outcome["applied"]
        assert [o["external"] for o in outcome["orphans"]] == sorted(["fiba:nobody", links[0]["external"]])

    def test_the_result_does_not_depend_on_the_order_of_the_decisions_and_repeating_it_changes_nothing(self, world):
        links, known, _ = world
        entries = [_d(links[1]["external"], links[1]["feb"]), _d(links[0]["external"], "feb:1003", status="linked")]
        once, _ = apply_link_decisions(links, entries, "fiba", known)
        assert apply_link_decisions(links, list(reversed(entries)), "fiba", known)[0] == once

    def test_no_decisions_returns_the_same_links(self, world):
        links, known, _ = world
        assert apply_link_decisions(links, [], "fiba", known) == (links, {"applied": [], "orphans": []})


class TestFile:
    def test_no_file_no_decisions(self, tmp_path):
        assert read_link_decisions(tmp_path) == [] and read_link_decisions(None) == []

    @pytest.mark.parametrize("bad", [
        _d("fiba:1", "feb:1", status="maybe"),
        _d("fiba:1", "1"),                                   # not a FEB person id
        _d("fiba:1", "feb:1", reason=""),
        _d("fiba:1", "feb:1", by=" "),
        _d("", "feb:1"),
        _d("fiba:1", "feb:1", source="mars"),
        _d("fiba:1", "feb:1", source="feb"),                 # the ids of FEB that are one person (#1407): two of FEB
        _d("feb:1", "feb:1", source="feb"),
    ])
    def test_an_invalid_decision_fails_loudly(self, tmp_path, bad):
        with pytest.raises(ValueError):
            read_link_decisions(_write(tmp_path, bad))

    def test_two_staff_links_for_one_external_or_the_same_rejection_twice_fail(self, tmp_path):
        with pytest.raises(ValueError):
            read_link_decisions(_write(tmp_path, _d("fiba:1", "feb:1", status="linked"), _d("fiba:1", "feb:2", status="linked")))
        with pytest.raises(ValueError):
            read_link_decisions(_write(tmp_path, _d("fiba:1", "feb:1"), _d("fiba:1", "feb:1")))

    def test_the_dump_is_sorted_without_timestamps_and_the_same_in_any_order(self, tmp_path):
        entries = [_d("fiba:2", "feb:1"), _d("fiba:1", "feb:9", status="linked"), _d("fiba:1", "feb:3"), _d("acb:5", "feb:1", source="acb")]
        first = dump_link_decisions(entries)
        assert first == dump_link_decisions(list(reversed(entries))) and first.endswith("\n") and "time" not in first
        assert [(d["source"], d["external"], d["feb"]) for d in json.loads(first)["decisions"]] == [("acb", "acb:5", "feb:1"), ("fiba", "fiba:1", "feb:3"), ("fiba", "fiba:1", "feb:9"), ("fiba", "fiba:2", "feb:1")]
        (tmp_path / "decisions").mkdir()
        (tmp_path / "decisions" / "links.json").write_text(first, encoding="utf-8")
        assert dump_link_decisions(read_link_decisions(tmp_path)) == first


class TestTwoIdsOfFeb:
    """The source ``feb`` (#1407): the pair has no order."""

    def test_the_staff_can_say_that_they_are_one_person_or_two(self, tmp_path):
        pairs = [_d("feb:1", "feb:2", source="feb", status="linked"), _d("feb:3", "feb:4", source="feb")]
        assert [(d["external"], d["feb"], d["status"]) for d in read_link_decisions(_write(tmp_path, *pairs))] == [("feb:1", "feb:2", "linked"), ("feb:3", "feb:4", "rejected")]

    @pytest.mark.parametrize("second", [("feb:1", "feb:3"), ("feb:3", "feb:1")])
    def test_a_person_can_have_three(self, tmp_path, second):
        """Review of #1415: «one link per player» is for the other sources; here the same three ids were an error or not depending on how each pair was written, and an invalid file stops every source."""
        assert len(read_link_decisions(_write(tmp_path, _d("feb:1", "feb:2", source="feb", status="linked"), _d(*second, source="feb", status="linked")))) == 2

    @pytest.mark.parametrize("status", ["linked", "rejected"])
    def test_a_pair_decided_twice_is_an_error_whichever_way_it_is_written(self, tmp_path, status):
        with pytest.raises(ValueError):
            read_link_decisions(_write(tmp_path, _d("feb:1", "feb:2", source="feb", status="linked"), _d("feb:2", "feb:1", source="feb", status=status)))


class TestStrictFile:
    def test_linked_and_rejected_for_the_same_person_contradict_each_other(self, tmp_path):
        with pytest.raises(ValueError):
            read_link_decisions(_write(tmp_path, _d("fiba:1", "feb:1", status="linked"), _d("fiba:1", "feb:1", status="rejected")))

    def test_rejecting_one_person_and_linking_another_for_the_same_external_is_fine(self, tmp_path):
        assert len(read_link_decisions(_write(tmp_path, _d("fiba:1", "feb:1"), _d("fiba:1", "feb:2", status="linked")))) == 2

    @pytest.mark.parametrize("document", [[], {"format": 1, "decisions": None}, {"format": 1, "decisions": {"a": 1}}, {"format": 1, "decisions": ["text"]}, "text"])
    def test_a_file_with_the_wrong_shape_is_a_value_error_not_a_traceback(self, tmp_path, document):
        (tmp_path / "decisions").mkdir(exist_ok=True)
        (tmp_path / "decisions" / "links.json").write_text(json.dumps(document), encoding="utf-8")
        with pytest.raises(ValueError):
            read_link_decisions(tmp_path)
