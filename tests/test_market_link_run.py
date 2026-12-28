"""``run_identity_links.py`` with staff decisions and the audit (#1315): ``DIR/decisions/links.json`` is applied after the automatic links, ``--audit FILE`` writes what changed against the previous
``links/<source>.json``, and an invalid decisions file stops the run without touching the links. Over the NCAA path, with a player whose country says nothing (the United States): her automatic link is a ``review`` (#1329: with country and age it would already be ``linked``)."""
import json
import sys
from pathlib import Path

import pytest

from src.market.review_queue import read_review_links, review_queue
from src.market.roster_store import read_rosters, write_season

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--source", "ncaa", "--ext"]


def feb(pid, name, birth, season="2024"):
    return {"person_id": f"feb:{pid}", "name": name, "birth": birth, "season": season, "team_id": "1", "nationality": "ESPAÑA"}


def ncaa(pid, name, years, season="2025"):
    return {"person_id": f"ncaa:{pid}", "name": name, "years": years, "country": "USA", "season": season, "team_id": "F:41", "sex": "F"}


@pytest.fixture()
def cli():
    sys.path.insert(0, str(ROOT))
    import run_identity_links

    return run_identity_links


@pytest.fixture()
def ext(tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09"), feb(2, "ARIADNA TERMIS CASAS", "2006-03-02")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [ncaa(7, "Silvia Gonzalez", 1)], teams=["F:41"])
    return tmp_path


def _decide(root, *entries):
    (root / "decisions").mkdir(exist_ok=True)
    (root / "decisions" / "links.json").write_text(json.dumps({"format": 1, "decisions": list(entries)}), encoding="utf-8")


def _document(root, source):
    return json.loads((root / "links" / f"{source}.json").read_text(encoding="utf-8"))


def _links(root, source="ncaa"):
    return _document(root, source)["links"]


STAFF = {"source": "ncaa", "external": "ncaa:7", "feb": "feb:1", "status": "linked", "reason": "Misma jugadora (club y año)", "by": "staff"}


def test_a_staff_link_turns_the_review_into_a_link_and_the_audit_says_what_changed(cli, ext, tmp_path):
    audit = tmp_path / "audit.json"
    assert cli.main([*ARGS, str(ext)]) == 0 and _links(ext)[0]["status"] == "review"
    _decide(ext, STAFF)
    assert cli.main([*ARGS, str(ext), "--audit", str(audit)]) == 0
    (link,) = _links(ext)
    assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:1", "staff")
    report = json.loads(audit.read_text(encoding="utf-8"))
    assert report["source"] == "ncaa" and report["alerts"] == 0
    assert [(c["external"], c["change"]) for c in report["changes"]] == [("ncaa:7", "linked")]
    assert report["decisions"]["applied"] == [{"external": "ncaa:7", "feb": "feb:1", "status": "linked"}]


def test_a_rejection_of_the_candidate_leaves_the_review_without_it(cli, ext):
    _decide(ext, {**STAFF, "status": "rejected", "reason": "Es otra Silvia"})
    cli.main([*ARGS, str(ext)])
    (link,) = _links(ext)
    assert link["status"] == "review" and link["candidates"] == []


def test_an_invalid_decisions_file_stops_the_run_and_leaves_the_links_as_they_were(cli, ext, capsys):
    cli.main([*ARGS, str(ext)])
    before = (ext / "links" / "ncaa.json").read_bytes()
    _decide(ext, {**STAFF, "reason": ""})
    assert cli.main([*ARGS, str(ext)]) == 2
    assert (ext / "links" / "ncaa.json").read_bytes() == before and "decisions/links.json" in capsys.readouterr().err


class TestAPersonWithTwoIds:
    """#1407: ``links/feb.json`` (``--source feb``) says which ids of FEB are one person, and the links of every source and the decisions of the staff are on the person, whatever id they were taken on."""

    @pytest.fixture()
    def two(self, cli, ext, tmp_path):
        """Silvia is ``feb:3`` in the roster of 2023 and ``feb:1`` in the one of 2024; Ariadna is only ``feb:2``."""
        write_season(ext / "rosters", "2023", [feb(3, "SILVIA GONZALEZ NAVARRO", "2006-02-09", season="2023")], teams=["1"])
        (ext / "archive").mkdir()
        assert cli.main(["--source", "feb", "--ext", str(ext), "--archive", str(ext / "archive")]) == 0
        return ext

    def test_the_ids_of_a_person_are_one_candidate_that_says_the_others_regression(self, cli, two):
        """Each id was a candidate, and a player with two candidates is a review for ever: 51 persons were like that."""
        cli.main([*ARGS, str(two)])
        [candidate] = _links(two)[0]["candidates"]
        assert (candidate["feb"], candidate["aliases"]) == ("feb:1", ["feb:3"])

    @pytest.mark.parametrize("decided_on", ["feb:1", "feb:3"])
    def test_a_decision_is_on_the_person_whatever_id_it_was_taken_on_regression(self, cli, two, decided_on):
        """#1370 asked the staff to acknowledge the other ids, and a decision on a person who got a new one was not applied until somebody decided again."""
        _decide(two, {**STAFF, "feb": decided_on})
        cli.main([*ARGS, str(two)])
        (link,) = _links(two)
        assert (link["status"], link["feb"], link["method"]) == ("linked", "feb:1", "staff")
        waiting, [(external, [she])] = _queue(two)
        assert waiting == [] and (external, she["feb"], she["aliases"]) == ("ncaa:7", "feb:1", ["feb:3"])

    def test_with_two_decisions_on_the_ids_of_a_person_the_one_on_the_id_that_stays_counts(self, cli, two):
        _decide(two, {**STAFF, "feb": "feb:3"}, {**STAFF, "status": "rejected"})
        cli.main([*ARGS, str(two)])
        (link,) = _links(two)
        assert link["status"] == "review" and link["candidates"] == []

    def test_a_person_the_staff_says_are_two_are_two_candidates_again(self, cli, two):
        _decide(two, {**STAFF, "source": "feb", "external": "feb:3", "feb": "feb:1", "status": "rejected"})
        cli.main(["--source", "feb", "--ext", str(two), "--archive", str(two / "archive")])
        cli.main([*ARGS, str(two)])
        assert _links(two, "feb") == [] and [c["feb"] for c in _links(two)[0]["candidates"]] == ["feb:1", "feb:3"]

    def test_two_ids_the_staff_separated_are_in_the_queue_to_join_them_again(self, cli, two):
        """#1413: they were joined by a rule and the profile where that was said no longer has the other id."""
        _decide(two, {**STAFF, "source": "feb", "external": "feb:3", "feb": "feb:1", "status": "rejected"})
        cli.main(["--source", "feb", "--ext", str(two), "--archive", str(two / "archive")])
        waiting, [(external, [she])] = _queue(two, "feb")
        assert waiting == [] and (external, she["feb"], she["name"]) == ("feb:3", "feb:1", "SILVIA GONZALEZ NAVARRO")
        assert "orphan" not in she and _document(two, "feb")["decisions"] == [{"external": "feb:3", "feb": "feb:1", "status": "rejected"}]

    @pytest.mark.parametrize("last_season, said", [("2024", {}), ("2025", {"name": "SILVIA GONZALEZ NAVARRO"})])
    def test_two_ids_the_staff_joined_say_what_only_the_run_knows_of_the_person(self, cli, two, last_season, said):
        """The other ids of the person, whether the one of the decision is the one that stays or not (review of #1419: then it said none, and rejecting the pair again was not on the whole person), and its name when it is
        not, because no row has it."""
        write_season(two / "rosters", "2023", [feb(3, "SILVIA GONZALEZ NAVARRO", "2006-02-09", season="2023"), feb(4, "SILVIA GONZALEZ", None, season="2023")], teams=["1"])
        write_season(two / "rosters", "2025", [feb(1 if last_season == "2024" else 4, "SILVIA GONZALEZ", None, season="2025")], teams=["1"])
        _decide(two, {**STAFF, "source": "feb", "external": "feb:4", "feb": "feb:1"}, {**STAFF, "source": "feb", "external": "feb:404", "feb": "feb:1"})
        cli.main(["--source", "feb", "--ext", str(two), "--archive", str(two / "archive")])
        assert {link["feb"] for link in _links(two, "feb")} == {"feb:1" if last_season == "2024" else "feb:4"}
        said = {**said, "aliases": ["feb:3", "feb:4"]}
        assert _document(two, "feb")["decisions"] == [{"external": "feb:4", "feb": "feb:1", "status": "linked", **said}, {"external": "feb:404", "feb": "feb:1", "status": "linked", **said, "orphan": True}]
        (_, [she]), _ = _queue(two, "feb")[1]
        assert she["aliases"] == ["feb:3"]                                                            # #1413: the other id of the pair is the player of the case, not one more of the person

    def test_the_audit_of_the_ids_says_what_changed_and_what_was_done_with_the_decisions(self, cli, two, tmp_path):
        audit = tmp_path / "audit.json"
        pair = {**STAFF, "source": "feb", "external": "feb:3", "feb": "feb:1", "status": "rejected"}
        _decide(two, pair, {**pair, "external": "feb:1", "feb": "feb:404", "status": "linked"})
        cli.main(["--source", "feb", "--ext", str(two), "--archive", str(two / "archive"), "--audit", str(audit)])
        report = json.loads(audit.read_text(encoding="utf-8"))
        assert [(c["external"], c["change"]) for c in report["changes"]] == [("feb:3", "disappeared")] and report["alerts"] == 1
        assert report["decisions"] == {"applied": [{"external": "feb:3", "feb": "feb:1", "status": "rejected"}], "orphans": [{"external": "feb:1", "feb": "feb:404", "status": "linked"}]}

    def test_a_second_run_changes_no_byte_and_without_the_archive_it_is_an_error(self, cli, two, capsys):
        first = (two / "links" / "feb.json").read_bytes()
        cli.main(["--source", "feb", "--ext", str(two), "--archive", str(two / "archive")])
        assert (two / "links" / "feb.json").read_bytes() == first and "1 linked, 0 to review" in capsys.readouterr().out
        assert cli.main(["--source", "feb", "--ext", str(two)]) == 1


def _queue(root, source="ncaa"):
    """What the publication says of the players of a source from what the run left in the archive: ``(who waits, who is decided)``, each with his candidates."""
    block = review_queue(read_review_links(root), [], read_rosters(root / "rosters"))["sources"][source]
    return [[(i["external"], i["candidates"]) for i in block.get(group, [])] for group in ("items", "decided")]


def test_a_staff_link_to_a_person_no_rule_proposes_shows_her_in_the_queue_to_undo_it_regression(cli, ext):
    """Review of #1402: a person the rule does not see is only in the decision, and it has to be in the queue or nobody could take it back."""
    _decide(ext, {**STAFF, "feb": "feb:2"})                                                       # the rule only sees feb:1
    cli.main([*ARGS, str(ext)])
    _, [(_, [she])] = _queue(ext)
    assert _links(ext)[0]["feb"] == she["feb"] == "feb:2" and "aliases" not in she


def test_a_decision_with_nobody_left_to_apply_it_to_stays_in_the_queue_and_says_it_regression(cli, ext):
    """Review of #1402: a player no rule finds a candidate for is not in the links, so his decision left the queue with no way to undo it. Here FEB corrects a birth and the age no longer fits."""
    _decide(ext, STAFF)
    cli.main([*ARGS, str(ext)])
    assert _links(ext)[0]["status"] == "linked" and "orphan" not in _queue(ext)[1][0][1][0]
    write_season(ext / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "1986-02-09")], teams=["1"])
    cli.main([*ARGS, str(ext)])
    waiting, [(external, [she])] = _queue(ext)
    assert _links(ext) == [] and waiting == []
    assert (external, she["feb"], she["orphan"]) == ("ncaa:7", "feb:1", True)


def test_a_decision_on_a_person_that_does_not_exist_is_told_apart_and_the_player_still_waits(cli, ext):
    _decide(ext, {**STAFF, "feb": "feb:404"})
    cli.main([*ARGS, str(ext)])
    waiting, [(external, [nobody])] = _queue(ext)
    assert [(e, [c["feb"] for c in candidates]) for e, candidates in waiting] == [("ncaa:7", ["feb:1"])]
    assert (external, nobody["feb"], nobody["name"], nobody["orphan"]) == ("ncaa:7", "feb:404", None, True)


def test_the_links_file_has_the_decisions_of_its_source_only_and_no_key_without_them(cli, ext):
    read = lambda: json.loads((ext / "links" / "ncaa.json").read_text(encoding="utf-8"))
    _decide(ext, {**STAFF, "source": "fiba", "external": "fiba:7"})
    cli.main([*ARGS, str(ext)])
    assert "decisions" not in read()
    _decide(ext, STAFF, {**STAFF, "source": "fiba", "external": "fiba:7"})
    cli.main([*ARGS, str(ext)])
    assert read()["decisions"] == [{"external": "ncaa:7", "feb": "feb:1", "status": "linked", "name": "SILVIA GONZALEZ NAVARRO"}]     # neither the reason nor who decided: nobody reads them here


def test_a_candidate_without_aliases_has_no_aliases_key(cli, ext):
    cli.main([*ARGS, str(ext)])
    assert all("aliases" not in c for c in _links(ext)[0]["candidates"])


def test_a_second_run_changes_no_byte_of_the_links_or_the_audit(cli, ext, tmp_path):
    _decide(ext, STAFF)
    audit = tmp_path / "audit.json"
    args = [*ARGS, str(ext), "--audit", str(audit)]
    cli.main(args)
    first = ((ext / "links" / "ncaa.json").read_bytes(), audit.read_bytes())
    cli.main(args)
    second = ((ext / "links" / "ncaa.json").read_bytes(), audit.read_bytes())
    assert second[0] == first[0]
    assert json.loads(second[1])["changes"] == []                 # nothing changed against the run before it: the audit of a repeated run is quiet


def test_without_decisions_or_audit_nothing_else_is_written(cli, ext):
    cli.main([*ARGS, str(ext)])
    assert sorted(p.name for p in ext.iterdir()) == ["links", "ncaa-rosters", "rosters"]
