"""``run_identity_links.py --source ncaa --ext DIR`` (#1293): the NCAA rosters of ``DIR/ncaa-rosters/`` and the FEB rosters of ``DIR/rosters/`` give ``DIR/links/ncaa.json``, ALWAYS with ``review`` (the staff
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


def test_the_candidates_are_written_as_reviews_and_nobody_is_linked(cli, ext, capsys):
    assert cli.main(["--source", "ncaa", "--ext", str(ext)]) == 0
    doc = json.loads((ext / "links" / "ncaa.json").read_text(encoding="utf-8"))
    assert doc["source"] == "ncaa" and [l["external"] for l in doc["links"]] == ["ncaa:7"]
    [link] = doc["links"]
    assert link["status"] == "review" and link["feb"] is None and [c["feb"] for c in link["candidates"]] == ["feb:1"]
    assert "0 linked, 1 to review" in capsys.readouterr().out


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


def test_a_review_of_the_ncaa_lends_no_bio_until_the_staff_confirms_it(cli, ext):
    """#1293: the bio an external source lends is read from the ``linked`` links only; the candidates of the NCAA are suggestions."""
    from src.market.external_bio import linked_persons, read_person_links

    cli.main(["--source", "ncaa", "--ext", str(ext)])
    document = json.loads((ext / "links" / "ncaa.json").read_text(encoding="utf-8"))
    assert document["links"] and linked_persons(document) == {} and read_person_links(ext, "ncaa") == {}
