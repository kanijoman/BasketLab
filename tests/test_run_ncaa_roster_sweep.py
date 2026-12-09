"""The entry point of the NCAA roster sweep (#1293): the seasons are those of the NCAA entries of the catalogue and a red run is how a standings that ESPN stopped giving is noticed."""
from test_external_ncaa_roster_sweep import FakeClient

import run_ncaa_roster_sweep as runner

CATALOGUE = [{"league": "ncaa", "season_value": "2025", "active": True}, {"league": "ncaa", "season_value": "2024", "active": False}, {"league": "acb", "season_value": "2030", "active": True},
             {"league": "ncaa", "season_value": "2025", "active": True}]


def test_the_seasons_are_the_ones_of_the_ncaa_entries_whether_paused_or_not_once_each():
    assert runner.ncaa_seasons(CATALOGUE) == [2024, 2025]


def test_it_sweeps_the_catalogue_seasons_into_the_folder_and_says_what_it_did(tmp_path, capsys):
    client = FakeClient({("F", 2025): ["41"], ("F", 2024): ["41"]})
    code = runner.main(["--out", str(tmp_path)], client=client, catalogue=CATALOGUE)
    assert code == 0 and (tmp_path / "2025.json").is_file() and "swept 2" in capsys.readouterr().out


def test_it_fails_when_nothing_answered_at_all(tmp_path):
    from src.external.ncaa_client import NcaaFetchError

    client = FakeClient({("F", 2025): ["1"]}, broken={("F", "1"): NcaaFetchError("HTTP 500")})
    assert runner.main(["--out", str(tmp_path)], client=client, catalogue=CATALOGUE) == 1
