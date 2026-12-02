"""The study of the seeds of the ratings (``scripts/seed_study.py``, #1168): on the REAL leagues of ``fixtures/season_seeds.json.gz`` the policies are what their names say, the production one is the criterion of
``season_seed`` and the archive is read the way its files are named."""
import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import seed_study  # noqa: E402
from test_season_seed import HISTORY, RAW  # noqa: E402

SEASONS = (2024, 2025)


def _mean(rows):
    return sum(loss for _, loss in rows) / len(rows)


@pytest.mark.parametrize("gender", ["M", "F"])
def test_seeding_beats_not_seeding_and_the_production_criterion_beats_the_carry_alone_on_average(gender):
    means = {name: sum(_mean(seed_study.losses(HISTORY, gender, s, policy)) for s in SEASONS) / 2 for name, policy in seed_study.POLICIES.items()}
    assert means["carry"] < means["none"] - 0.002
    assert means["production"] < means["carry"]


def test_a_season_is_forecast_game_by_game_from_the_first_one_with_the_games_played_by_the_less_known_team():
    rows = seed_study.losses(HISTORY, "F", 2025, seed_study.POLICIES["none"])
    games = sum(len(g.games) for g in HISTORY if g.gender == "F" and g.season == 2025)
    assert len(rows) == games and rows[0][0] == 0 and max(n for n, _ in rows) > 20 and all(loss > 0 for _, loss in rows)


def test_the_policies_that_change_nothing_give_the_same_losses_as_the_carry():
    carry = seed_study.losses(HISTORY, "M", 2025, seed_study.POLICIES["carry"])
    same = seed_study.losses(HISTORY, "M", 2025, {**seed_study.POLICIES["carry"], "k": 1.0, "variance": 50.0})
    assert same == carry
    assert seed_study.losses(HISTORY, "M", 2025, seed_study.POLICIES["k=0.8"]) != carry


def test_the_bootstrap_is_seeded_and_says_nothing_for_equal_forecasts():
    a = [0.5, 0.7, 0.6, 0.9, 0.4] * 20
    assert seed_study.bootstrap(a, a) == (0.0, 0.0, 0.0)
    b = [x - 0.1 for x in a]
    result = seed_study.bootstrap(a, b)
    assert result == seed_study.bootstrap(a, b) and result[1] <= result[0] <= result[2] and result[1] > 0


def test_the_archive_is_read_by_the_names_of_its_files(tmp_path):
    item = next(i for i in RAW if i["collection"].startswith("PRIMERA_FEB_2024_2025"))
    escaped = item["collection"].replace("Ú", "~C3~9A")
    with gzip.open(tmp_path / f"{escaped}.jsonl.gz", "wt", encoding="utf-8") as handle:
        for h, a, hc, ac, hp, ap, start in item["games"][:40]:
            handle.write(json.dumps({"HEADER": {"time": "FINAL", "starttime": start, "TEAM": [{"id": h, "pts": str(hp), "teamCode": hc}, {"id": a, "pts": str(ap), "teamCode": ac}]}}) + "\n")
    (tmp_path / "PRIMERA_FEB_2024_2025_Playoff_Final.jsonl.gz").write_bytes(gzip.compress(b""))
    with gzip.open(tmp_path / "FBCYL_1~C2~AA_FASE-GRUPO_A-1_2026_.jsonl.gz", "wt", encoding="utf-8") as handle:      # FBCYL has no HEADER.TEAM: it is not read, not even tried
        handle.write(json.dumps({"stats": {"teams": []}, "moves": []}) + chr(10))
    groups = seed_study.load_archive(tmp_path)
    assert len(groups) == 1 and (groups[0].gender, groups[0].level, groups[0].season) == ("M", 2, 2024) and len(groups[0].games) == 40
    assert [(g.home, g.home_points) for g in groups[0].games] == [(h, float(hp)) for h, a, hc, ac, hp, ap, s in item["games"][:40]]


def test_the_table_has_a_row_per_policy_and_no_gaps():
    text = seed_study.table(HISTORY, SEASONS)
    for name in seed_study.POLICIES:
        assert f"| {name} |" in text
    assert "nan" not in text.lower() and "## M:" in text and "## F:" in text


def test_a_stretch_or_a_gender_without_games_is_said_not_a_crash():
    only_men = [g for g in HISTORY if g.gender == "M"]
    text = seed_study.table(only_men, SEASONS)
    assert "## F: 0 games" in text and "no games" in text and "## M:" in text
