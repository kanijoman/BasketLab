"""NCAA men play two halves of 20 minutes (#1131): the minutes of the game, the elapsed time of a play and the end of the game must follow the period scheme of the document,
not the FEB one (four quarters of 10). Real games of ``tests/fixtures/ncaa``; FEB keeps what it had."""
import pytest
from db_helpers import new_mock_db
from ncaa_helpers import fixture

from src.database.aggregation.pipeline_builder import AggregationPipelineBuilder
from src.external.ncaa_canonical import to_canonical
from src.external.ncaa_page import parse_summary
from src.live_core.clock import FEB_SCHEME, Scheme
from src.pbp.game_events import game_events
from src.pbp.onoff_stats import game_onoff
from src.pbp.period_scheme import scheme_of

ENTRY_M = {"competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "gender": "M", "conference": "WCC"}
ENTRY_F = {"competition": "D1 Women", "season_value": "2025", "season_label": "2025/2026", "gender": "F", "conference": "Big East"}
MENS, MENS_OT, WOMENS = "game_mens_401829197", "game_mens_ot_401812120", "game_womens_401825641"


def doc(name, entry=ENTRY_M):
    return to_canonical(parse_summary(fixture(name)), entry, {})


@pytest.mark.parametrize("name, entry, expected", [(MENS, ENTRY_M, Scheme(2, 20)), (MENS_OT, ENTRY_M, Scheme(2, 20)), (WOMENS, ENTRY_F, Scheme(4, 10))])
def test_the_canonical_document_says_its_period_scheme(name, entry, expected):
    assert scheme_of(doc(name, entry)) == expected


def test_a_feb_document_without_scheme_is_four_quarters_of_ten():
    assert scheme_of({"HEADER": {"TEAM": [{"id": "1"}, {"id": "2"}]}}) == FEB_SCHEME == Scheme(4, 10)


@pytest.mark.parametrize("name, entry, minutes", [(MENS, ENTRY_M, 40), (MENS_OT, ENTRY_M, 45), (WOMENS, ENTRY_F, 40)])
def test_the_minutes_of_a_game_follow_its_scheme_regression(name, entry, minutes):
    """Two halves were counted as ``40 + 5 x (2 - 4) = 30`` minutes: pace 33 % too high, ORtg/DRtg 25 % too low."""
    col = new_mock_db("scheme")["G"]
    col.insert_one(doc(name, entry))
    rows = list(col.aggregate(AggregationPipelineBuilder.build_season_rows_pipeline()))

    assert {r["game_minutes"] for r in rows} == {minutes}


def test_the_second_half_starts_where_the_first_ends_regression():
    """Half 2 at 20:00 remaining is the minute 20 of the game, not the minute 10 of a quarter-based clock (#1216: the plays as the replay of the engine reads them)."""
    events = game_events(doc(MENS), False)
    first, second = [e.elapsed for e in events if e.period == 1], [e.elapsed for e in events if e.period == 2]
    assert min(first) >= 0 and max(first) <= 1200 <= min(second) and max(second) <= 2400


def test_every_play_of_a_real_mens_game_is_inside_the_game_and_the_replay_lasts_two_halves_regression():
    onoff = game_onoff(doc(MENS), False)
    assert onoff.game_seconds == 2400
    for team in onoff.team_ids:
        assert sum(f["seconds"] for f in onoff.fives[team].values()) + onoff.gap[team]["seconds"] == 2400


def test_the_minutes_checks_of_a_real_mens_game_cover_two_halves_of_twenty_regression():
    """The reconciliation of minutes counted every period as 10 minutes: a men's game gave 20 minutes of lines against 40 of box."""
    from src.market.minutes_reconciliation import _team_seconds
    game = doc(MENS)
    team = game["BOXSCORE"]["TEAM"][0]
    lines = game["PLAYBYPLAY"]["LINES"]
    worked = _team_seconds(lines, team, [1, 2], scheme_of(game))

    assert sum(worked.values()) == 5 * 2400 if sum(1 for p in team["PLAYER"] if p.get("sta")) == 5 else True
    assert max(worked.values()) <= 2400


def test_the_lineup_duration_and_the_inout_minutes_follow_the_scheme():
    """Two halves of 20 and an overtime of 5: the replay lasts 2700 seconds, every five and gap of each team add up to it (#1216, the replay of the lineups and the IN/OUT)."""
    onoff = game_onoff(doc(MENS_OT), False)
    assert onoff.game_seconds == 2400 + 300
    for team in onoff.team_ids:
        assert sum(f["seconds"] for f in onoff.fives[team].values()) + onoff.gap[team]["seconds"] == 2400 + 300


def test_a_player_still_on_court_when_an_overtime_ends_is_counted_up_to_its_end_regression():
    """CodeRabbit (#1196): a player on court at the end of an overtime lost the time played after the regulation. ON + OFF of every player is the whole game, overtime included."""
    onoff = game_onoff(doc(MENS_OT), False)
    for player in onoff.players.values():
        assert player["on"]["seconds"] + player["off"]["seconds"] == 2400 + 300
    assert max(c for p in onoff.players.values() for c in p["changes"] or [0]) <= 2400 + 300
