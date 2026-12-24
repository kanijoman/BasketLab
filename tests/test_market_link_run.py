"""``run_identity_links.py`` with staff decisions and the audit (#1315): ``DIR/decisions/links.json`` is applied after the automatic links, ``--audit FILE`` writes what changed against the previous
``links/<source>.json`` and which FEB ids look like one person, and an invalid decisions file stops the run without touching the links. Over the NCAA path, with a player whose country says nothing (the United States): her automatic link is a ``review`` (#1329: with country and age it would already be ``linked``)."""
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


def _links(root, source="ncaa"):
    return json.loads((root / "links" / f"{source}.json").read_text(encoding="utf-8"))["links"]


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


def test_the_alias_groups_of_the_rosters_are_in_the_audit(cli, ext, tmp_path):
    write_season(ext / "rosters", "2023", [feb(3, "SILVIA GONZALEZ NAVARRO", "2006-02-09", season="2023")], teams=["1"])
    audit = tmp_path / "audit.json"
    cli.main([*ARGS, str(ext), "--audit", str(audit)])
    assert json.loads(audit.read_text(encoding="utf-8"))["aliases"] == [["feb:1", "feb:3"]]


def test_a_candidate_with_alias_ids_carries_them_so_the_staff_can_acknowledge_them_and_the_decision_then_applies(cli, ext, tmp_path):
    """#1370: the staff proposes from the queue, which shows what the links say; a decision on a person with an alias that does not list it is ``invalidated``. The links now carry the aliases of each candidate."""
    write_season(ext / "rosters", "2023", [feb(3, "SILVIA GONZALEZ NAVARRO", "2006-02-09", season="2023")], teams=["1"])
    cli.main([*ARGS, str(ext)])
    candidates = _links(ext)[0]["candidates"]
    assert [(c["feb"], c.get("aliases")) for c in candidates] == [("feb:1", ["feb:3"]), ("feb:3", ["feb:1"])]        # both ids of the one person are candidates
    first = (ext / "links" / "ncaa.json").read_bytes()
    cli.main([*ARGS, str(ext)])
    assert (ext / "links" / "ncaa.json").read_bytes() == first                                    # a repeat changes no byte
    audit = tmp_path / "audit.json"
    _decide(ext, STAFF)                                                                          # it does not acknowledge the alias: invalidated, reported
    cli.main([*ARGS, str(ext), "--audit", str(audit)])
    assert json.loads(audit.read_text(encoding="utf-8"))["decisions"]["invalidated"] == [{"external": "ncaa:7", "feb": "feb:1", "status": "linked", "aliases": ["feb:3"]}]
    _decide(ext, {**STAFF, "aliases": candidates[0]["aliases"]})                    # the one the queue showed: applied
    cli.main([*ARGS, str(ext), "--audit", str(audit)])
    assert _links(ext)[0]["status"] == "linked"


def _queue(root):
    """What the publication says of the NCAA players from what the run left in the archive: ``(who waits, who is decided)``, each with his candidates."""
    block = review_queue(read_review_links(root), [], read_rosters(root / "rosters"))["sources"]["ncaa"]
    return [[(i["external"], i["candidates"]) for i in block.get(group, [])] for group in ("items", "decided")]


def test_a_staff_link_that_stopped_counting_shows_in_the_queue_the_new_id_of_a_person_no_rule_proposes_regression(cli, ext):
    """Review of #1402: the queue copied the ids that the decision acknowledged. When FEB gives that person another one the pipeline no longer applies the link and, if no rule proposes her, nothing said it: the page
    took the case as decided, and the player lost his link for ever without anybody knowing."""
    _decide(ext, {**STAFF, "feb": "feb:2"})                                                       # the rule only sees feb:1
    cli.main([*ARGS, str(ext)])
    _, [(_, [she])] = _queue(ext)
    assert _links(ext)[0]["feb"] == she["feb"] == "feb:2" and "aliases" not in she
    write_season(ext / "rosters", "2023", [feb(3, "ARIADNA TERMIS CASAS", "2006-03-02", season="2023")], teams=["1"])
    cli.main([*ARGS, str(ext)])
    waiting, [(external, [she])] = _queue(ext)
    assert [(e, [c["feb"] for c in candidates]) for e, candidates in waiting] == [("ncaa:7", ["feb:1"])]                # not applied: he waits again
    assert (external, she["feb"], she["aliases"]) == ("ncaa:7", "feb:2", ["feb:3"])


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
    assert read()["decisions"] == [{"external": "ncaa:7", "feb": "feb:1", "status": "linked"}]     # neither the reason nor who decided: nobody reads them here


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
