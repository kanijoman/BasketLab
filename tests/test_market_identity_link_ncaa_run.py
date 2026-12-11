"""``run_identity_links.py --source ncaa --ext DIR`` (#1293, #1329): the NCAA rosters of ``DIR/ncaa-rosters/`` and the FEB rosters of ``DIR/rosters/`` give ``DIR/links/ncaa.json``; with strong evidence (a single candidate, its country AND its age) it is ``linked``, the rest ``review`` (the staff
confirms: the queue of #980 is deferred, so the candidates are published as suggestions and nobody is ``linked``).
"""
import json
import sys
from pathlib import Path

import pytest

from src.market.roster_store import write_season

ROOT = Path(__file__).resolve().parents[1]


def feb(pid, name, birth, season="2024", nationality="ESPAÑA"):
    return {"person_id": f"feb:{pid}", "name": name, "birth": birth, "season": season, "team_id": "1", "nationality": nationality}


def ncaa(pid, name, years, season="2025", country="ESP", sex="F"):
    return {"person_id": f"ncaa:{pid}", "name": name, "years": years, "country": country, "season": season, "team_id": f"{sex}:41", "sex": sex}


@pytest.fixture()
def cli():
    sys.path.insert(0, str(ROOT))
    import run_identity_links

    return run_identity_links


@pytest.fixture()
def ext(tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09"), feb(2, "ARIADNA TERMIS CASAS", "2006-03-02")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [ncaa(7, "Silvia Gonzalez", 1), ncaa(8, "Una Americana", 2, country="USA")], teams=["F:41"])
    return tmp_path


def links(ext):
    return {l["external"]: l for l in json.loads((ext / "links" / "ncaa.json").read_text(encoding="utf-8"))["links"]}


def test_a_single_candidate_with_country_and_age_is_linked_regression(cli, ext, capsys):
    """#1329: the strong evidence links by itself (before, everything was ``review`` and nobody was linked)."""
    assert cli.main(["--source", "ncaa", "--ext", str(ext)]) == 0
    [link] = links(ext).values()
    assert link["external"] == "ncaa:7" and link["status"] == "linked" and link["feb"] == "feb:1" and {"country", "age"} <= set(link["shared"]) and link["name"]
    assert "1 linked, 0 to review" in capsys.readouterr().out


def test_a_single_candidate_without_the_age_is_a_review(cli, tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [ncaa(7, "Silvia Gonzalez", 1)], teams=["F:41"])
    cli.main(["--source", "ncaa", "--ext", str(tmp_path)])
    [link] = links(tmp_path).values()
    assert link["status"] == "review" and link["feb"] is None and [c["feb"] for c in link["candidates"]] == ["feb:1"]


def test_two_candidates_are_a_review_even_with_the_evidence(cli, tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09"), feb(2, "SILVIA GONZALEZ PEREZ", "2006-05-01")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [ncaa(7, "Silvia Gonzalez", 1)], teams=["F:41"])
    cli.main(["--source", "ncaa", "--ext", str(tmp_path)])
    [link] = links(tmp_path).values()
    assert link["status"] == "review" and sorted(c["feb"] for c in link["candidates"]) == ["feb:1", "feb:2"]


def test_a_person_that_is_the_only_candidate_of_two_players_links_neither(cli, tmp_path):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [ncaa(7, "Silvia Gonzalez", 1), ncaa(9, "Silvia Gonzalez N", 1)], teams=["F:41"])
    cli.main(["--source", "ncaa", "--ext", str(tmp_path)])
    found = links(tmp_path)
    assert {l["status"] for l in found.values()} == {"review"} and len(found) == 2 and all([c["feb"] for c in l["candidates"]] == ["feb:1"] for l in found.values())


def test_a_second_run_of_the_linked_changes_no_byte_and_lends_the_bio_of_the_link(cli, ext):
    from src.market.external_bio import read_person_links

    cli.main(["--source", "ncaa", "--ext", str(ext)])
    first = (ext / "links" / "ncaa.json").read_bytes()
    cli.main(["--source", "ncaa", "--ext", str(ext)])
    assert (ext / "links" / "ncaa.json").read_bytes() == first and read_person_links(ext, "ncaa") == {"ncaa:7": "feb:1"}


def test_a_second_run_changes_no_byte(cli, ext):
    args = ["--source", "ncaa", "--ext", str(ext)]
    cli.main(args)
    first = (ext / "links" / "ncaa.json").read_bytes()
    cli.main(args)
    assert (ext / "links" / "ncaa.json").read_bytes() == first


def test_without_the_rosters_of_the_ncaa_it_is_an_error_not_an_empty_file(cli, tmp_path, capsys):
    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09")], teams=["1"])
    assert cli.main(["--source", "ncaa", "--ext", str(tmp_path)]) == 1
    assert not (tmp_path / "links" / "ncaa.json").exists() and "ncaa-rosters" in capsys.readouterr().out


def test_a_review_of_the_ncaa_lends_no_bio_until_the_staff_confirms_it(cli, tmp_path):
    """#1293: the bio an external source lends is read from the ``linked`` links only; the candidates of the NCAA are suggestions."""
    from src.market.external_bio import linked_persons, read_person_links

    write_season(tmp_path / "rosters", "2024", [feb(1, "SILVIA GONZALEZ NAVARRO", "2006-02-09"), feb(2, "SILVIA GONZALEZ PEREZ", "2006-05-01")], teams=["1"])
    write_season(tmp_path / "ncaa-rosters", "2025", [ncaa(7, "Silvia Gonzalez", 1)], teams=["F:41"])
    cli.main(["--source", "ncaa", "--ext", str(tmp_path)])
    document = json.loads((tmp_path / "links" / "ncaa.json").read_text(encoding="utf-8"))
    assert document["links"] and linked_persons(document) == {} and read_person_links(tmp_path, "ncaa") == {}
