"""What each five and each player ON and OFF the court did in a finished game (#1215): ``game_onoff`` replays the game with the court model and the box rules of the live
engine (``LiveGame`` with the starters of the box) and the exact possessions of the tracker (``analyse_game``, what ``DERIVED`` stores). Convention (approved 30/11/2026): an
event, and a possession, belong to the five on court when they happen (a possession, at the event that ends it).

The checks are properties a real game must hold: the fives add up to the score and the possessions of the tracker, ON + OFF of a player is her team, and her ON +/- is the
official one of the box score (``pllss``).
"""
import gzip
import json
from pathlib import Path

import pytest

from src.pbp.game_possessions import analyse_game
from src.pbp.onoff_stats import game_onoff
from tests.builders import OWN, RIVAL, Match

FIXTURES = Path(__file__).parent / "fixtures"
COUNTERS = ("fgm_2", "fga_2", "fgm_3", "fga_3", "ftm", "fta", "orb", "drb", "ast", "stl", "blk", "tov", "pf", "points_for", "points_against", "possessions", "opp_possessions")


def _load(name):
    return json.loads(gzip.decompress((FIXTURES / name).read_bytes()))


@pytest.fixture(scope="module", params=["onoff/feb_2536901.json.gz", "fbcyl_game_ok.json.gz"], ids=["feb", "fbcyl"])
def real(request):
    game = _load(request.param)
    return game, game_onoff(game, request.param.startswith("fbcyl"))


def test_the_fives_add_up_to_the_score_and_to_the_time_of_the_game(real):
    game, onoff = real
    for team in onoff.team_ids:
        fives = onoff.fives[team].values()
        assert sum(f["points_for"] for f in fives) + onoff.gap[team]["points_for"] == onoff.score[team]
        assert sum(f["seconds"] for f in fives) + onoff.gap[team]["seconds"] == onoff.game_seconds


def test_the_possessions_of_the_fives_are_the_ones_of_the_tracker(real):
    game, onoff = real
    analysis = analyse_game(game)
    for team in onoff.team_ids:
        counted = sum(1 for p in analysis.possessions if p.team_id == team and p.counted)
        assert sum(f["possessions"] for f in onoff.fives[team].values()) + onoff.gap[team]["possessions"] == counted
        other = next(t for t in onoff.team_ids if t != team)
        assert sum(f["opp_possessions"] for f in onoff.fives[team].values()) + onoff.gap[team]["opp_possessions"] == sum(
            1 for p in analysis.possessions if p.team_id == other and p.counted)


def test_on_plus_off_of_every_player_is_her_team(real):
    _, onoff = real
    for player in onoff.players.values():
        total = onoff.team_totals[player["team"]]
        assert {k: player["on"][k] + player["off"][k] for k in COUNTERS} == {k: total[k] for k in COUNTERS}


def test_the_on_court_plus_minus_is_the_official_one_of_the_box_score():
    """FEB's box score has each player's +/- (``pllss``): the court model of the engine with the starters of the box gives the same one for every player of the game."""
    game = _load("onoff/feb_2536901.json.gz")
    onoff = game_onoff(game, False)
    official = {str(p["id"]): int(p["pllss"]) for team in game["BOXSCORE"]["TEAM"] for p in team["PLAYER"] if str(p.get("min") or "0") != "0"}
    ours = {pid: p["on"]["points_for"] - p["on"]["points_against"] for pid, p in onoff.players.items() if pid in official}
    assert ours == official


def _five(team, at=0):
    return ["a", "b", "c", "d", "e"] if team == OWN else ["r1", "r2", "r3", "r4", "r5"]


def test_a_possession_ended_by_a_basket_belongs_to_the_five_that_played_it_not_to_the_one_after_the_stoppage():
    """The rival scores and, in the dead ball, we change «e» for «f»: that possession of the rival is defended by the five with «e», even though the tracker only closes it
    when we play the next one."""
    match = Match().lineup(OWN, _five(OWN)).lineup(RIVAL, _five(RIVAL))
    match.score(OWN, 2, 20, player="a").score(RIVAL, 2, 40, player="r1").substitution(OWN, "e", "f", at=40).score(OWN, 2, 60, player="a")
    onoff = game_onoff(match.document(), False)
    with_e, with_f = (onoff.fives[OWN][key] for key in (("a", "b", "c", "d", "e"), ("a", "b", "c", "d", "f")))
    assert (with_e["possessions"], with_e["opp_possessions"], with_e["points_against"]) == (1, 1, 2)
    assert (with_f["possessions"], with_f["opp_possessions"], with_f["points_for"]) == (1, 0, 2)


def test_a_combination_keeps_one_segment_while_a_change_does_not_split_it():
    """{a, b} stays on court while «e» goes out and comes back: one segment for the pair, two for the five with «e»."""
    match = Match().lineup(OWN, _five(OWN)).lineup(RIVAL, _five(RIVAL))
    match.score(OWN, 2, 20, player="a").substitution(OWN, "e", "f", at=100).score(OWN, 2, 120, player="b").substitution(OWN, "f", "e", at=200).score(OWN, 2, 260, player="a")
    onoff = game_onoff(match.document(), False)
    combos = onoff.combinations(OWN, 2)
    assert combos[("a", "b")]["segments"] == 1 and combos[("a", "b")]["seconds"] == 260
    fives = onoff.combinations(OWN, 5)
    assert fives[("a", "b", "c", "d", "e")]["segments"] == 2 and fives[("a", "b", "c", "d", "f")]["segments"] == 1


def test_the_result_is_the_same_on_a_second_pass():
    game = _load("onoff/feb_2536901.json.gz")
    first, second = game_onoff(game, False), game_onoff(game, False)
    assert first.fives == second.fives and first.players == second.players


def test_the_team_box_of_the_replay_is_the_official_one():
    """What the fives and the ON/OFF add up to is the box score of FEB for every counter the engine reads as the box does: the shots, points, turnovers, assists, steals,
    blocks and the fouls (every foul of a player, as the ``pf`` column counts them, not only the team fouls of the bonus)."""
    game = _load("onoff/feb_2536901.json.gz")
    onoff = game_onoff(game, False)
    names = {"fga_2": "p2a", "fgm_2": "p2m", "fga_3": "p3a", "fgm_3": "p3m", "fta": "p1a", "ftm": "p1m", "points_for": "pts", "tov": "to", "ast": "assist", "stl": "st",
             "blk": "bs", "pf": "pf"}
    for team in game["BOXSCORE"]["TEAM"]:
        ours = onoff.team_totals[str(team["id"])]
        assert {k: ours[k] for k in names} == {k: int(team["TOTAL"][v]) for k, v in names.items()}


# --- the court model of a finished game: who starts and who is on court (review of #1218) --------------------------------------------

def _with_bench_technical(game):
    """The real FBCYL game with a technical foul of a bench player (875444, who enters at 6:23 of the 1st period) a few seconds after the tip-off."""
    import copy
    game = copy.deepcopy(game)
    entry = next(m for m in game["moves"] if m["actorId"] == 875444)
    technical = {**entry, "move": "Técnica", "min": 9, "sec": 50, "idMove": -1, "eventUuid": "technical-of-the-bench"}
    at = next(i for i, m in enumerate(game["moves"]) if m["move"] != "Entra al campo")
    game["moves"].insert(at, technical)
    return game


def test_fbcyl_starters_are_the_explicit_entries_of_the_tip_off_not_a_bench_technical_regression():
    """FBCYL writes the five of the tip-off as entries at 0:00: a bench player whose first move is a technical foul is not a sixth starter."""
    from src.pbp.game_events import game_events
    from src.pbp.onoff_stats import tip_off_starters

    game = _with_bench_technical(_load("fbcyl_game_ok.json.gz"))
    starters = tip_off_starters(game, game_events(game, True), is_fbcyl=True)
    assert "875444" not in starters
    assert sorted(team for team in starters.values()).count("46519") == 5


def test_a_bench_technical_does_not_put_her_on_court_from_the_tip_off_regression():
    """With the starters of the box, a player who is not one of them comes on court with her entry or with a play only someone on court makes, from that moment: a foul
    (a technical from the bench) says nothing, as for a player who comes back (``_re_enters``)."""
    match = Match().lineup(RIVAL, _five(RIVAL))
    for i, pid in enumerate(_five(OWN)):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.foul(OWN, "f", 100, kind="technical").substitution(OWN, "e", "f", at=300).score(OWN, 2, 320, player="f")
    doc = match.document()
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in _five(OWN) else "0"
    onoff = game_onoff(doc, False)
    assert onoff.gap[OWN]["seconds"] == 0
    assert onoff.players["f"]["on"]["seconds"] == 20


def test_a_player_who_first_appears_with_a_play_after_a_lost_entry_is_on_court_from_that_play():
    """«e» goes out and FEB lost the entry of «f»: «f» is on court from her first play, not from the tip-off (and her +/- starts there)."""
    match = Match().lineup(RIVAL, _five(RIVAL))
    for i, pid in enumerate(_five(OWN)):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.score(RIVAL, 3, 200).exit(OWN, "e", at=300).score(OWN, 2, 310, player="f")
    doc = match.document()
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in _five(OWN) else "0"
    onoff = game_onoff(doc, False)
    f = onoff.players["f"]["on"]
    assert (f["seconds"], f["points_for"], f["points_against"]) == (0, 2, 0)


def test_a_starter_of_the_box_with_no_event_in_the_game_is_on_court_in_her_inout():
    """A starter (``inn`` = 1) who does nothing the feed writes is still on court from the tip-off: her IN is the time of her five, not zero."""
    from src.pbp.onoff_stats import inout_blocks

    match = Match().lineup(RIVAL, _five(RIVAL))
    for i, pid in enumerate(_five(OWN)[:4]):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    match.score(RIVAL, 2, 500)
    doc = match.document()
    doc["BOXSCORE"]["TEAM"][0]["PLAYER"].append({"id": "e", "name": "e"})
    for team in doc["BOXSCORE"]["TEAM"]:
        for player in team["PLAYER"]:
            player["inn"] = "1" if player["id"] in _five(OWN) else "0"
    blocks = inout_blocks(game_onoff(doc, False), "e", OWN)
    assert blocks["in"]["minutes"] == 500 / 60 and blocks["in"]["points_for"] == 8


def test_a_feb_change_at_the_tip_off_is_not_the_five_of_the_game():
    """FEB does not write its five of the tip-off: one entry at 0:00 is a change, not the five, and the players who play from the tip-off without an entry line still start
    (a box without ``inn``). Only a whole five of entries (FBCYL) replaces the rule."""
    from src.pbp.game_events import game_events
    from src.pbp.onoff_stats import tip_off_starters

    match = Match().lineup(RIVAL, _five(RIVAL)).lineup(OWN, ["a"])
    for i, pid in enumerate(_five(OWN)[1:]):
        match.score(OWN, 2, 10 + 10 * i, player=pid)
    doc = match.document()
    starters = tip_off_starters(doc, game_events(doc, False), is_fbcyl=False)
    assert sorted(pid for pid, team in starters.items() if team == OWN) == _five(OWN)


def test_the_rebounds_of_the_replay_are_the_box_plus_the_team_rebounds():
    """FEB's ``TOTAL`` leaves out the team rebounds (DATA_FORMATS) and the engine counts them, offensive for the team that missed (LIVE, «Ofensivo = rebota el mismo equipo
    que falló»): in 2536901 the replay has the official rebounds of the players plus every team rebound line (#1217: not a bug, the comparison with ``TOTAL`` was)."""
    from src.pbp.game_events import game_events
    from src.pbp.game_possessions import rebound_sides

    game = _load("onoff/feb_2536901.json.gz")
    onoff = game_onoff(game, False)
    events = sorted(game_events(game, False), key=lambda e: (e.elapsed, e.num))
    team_lines = {(e.team_id, side): 0 for e in events for side in ("orb", "drb")}
    for event, side in rebound_sides(events):
        if not event.player_id:
            team_lines[(event.team_id, side)] += 1
    for team in game["BOXSCORE"]["TEAM"]:
        tid, total = str(team["id"]), team["TOTAL"]
        assert onoff.team_totals[tid]["orb"] == int(total["ro"]) + team_lines[(tid, "orb")]
        assert onoff.team_totals[tid]["drb"] == int(total["rd"]) + team_lines[(tid, "drb")]
