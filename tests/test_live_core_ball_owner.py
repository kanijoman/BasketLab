"""Who has the ball right now and the free throws that are waiting, for the scoreboard of the app and the last minutes of the win probability (issues #497 and #1446).

An indicator, not an official statistic: it is read from the events as they come (the exact possessions of ``possessions.py`` are only known once a possession is closed).
"""
import gzip
import json
from pathlib import Path

import pytest

from builders import OWN, RIVAL, Match
from src.live_core.engine import LiveEngine
from src.live_core.fbcyl_adapter import to_feb_document
from src.live_core.state import LiveGame

ROOT = Path(__file__).resolve().parent


def ball(match):
    return match.snapshot()["ball"]


def owner(match):
    return (ball(match) or {}).get("team_id")


def test_nobody_has_the_ball_before_the_first_action_nor_between_two_periods():
    assert ball(Match()) is None
    assert ball(Match().score(OWN, 2, at=590).period_end(1)) is None
    assert ball(Match().score(OWN, 2, at=590).substitution(OWN, "p1", "p6", at=600)) is None         # the feed lost the end of the quarter: the clock says it


@pytest.mark.parametrize("points", [2, 3])
def test_after_a_basket_the_ball_is_the_rivals_and_it_says_since_when(points):
    assert ball(Match().score(OWN, points, at=95)) == {"team_id": RIVAL, "since": 95, "why": "made_basket"}
    assert owner(Match().score(RIVAL, points, at=95)) == OWN


def test_after_a_miss_the_ball_is_nobodys_until_the_rebound():
    assert ball(Match().miss(OWN, at=10)) == {"team_id": None, "since": 10, "why": "miss"}
    assert owner(Match().miss(OWN, at=10).rebound(RIVAL, at=11)) == RIVAL
    assert owner(Match().miss(OWN, at=10).rebound(OWN, at=11)) == OWN


def test_a_turnover_gives_it_to_the_rival_and_a_steal_to_who_makes_it():
    assert owner(Match().turnover(OWN, at=10)) == RIVAL
    assert owner(Match().steal(RIVAL, at=10)) == RIVAL


def test_substitutions_timeouts_and_fouls_that_do_not_say_their_penalty_do_not_move_it():
    match = Match().score(OWN, 2, at=10)
    assert owner(match.substitution(RIVAL, "r1", "r6", at=12)) == owner(match.timeout(OWN, at=12)) == owner(match.foul(RIVAL, "r6", at=14)) == RIVAL


def test_a_foul_without_free_throws_gives_it_to_who_suffers_it():
    """An offensive foul, or one on a loose ball: nobody had it and the next line may take 20 seconds."""
    assert owner(Match().score(OWN, 2, at=10).foul(RIVAL, "r1", at=18, kind="offensive", free_throws=0)) == OWN
    assert ball(Match().miss(RIVAL, at=30).foul(RIVAL, "r1", at=31, free_throws=0)) == {"team_id": OWN, "since": 31, "why": "foul"}


# -- free throws ------------------------------------------------------------------------------------------------------------------------


def two_shots(kind="personal", **kw):
    """The rival has just scored, we have the ball and one of theirs makes a foul of two free throws."""
    return Match().score(RIVAL, 2, at=100).foul(RIVAL, "r1", at=110, kind=kind, free_throws=2, **kw)


def test_while_the_free_throws_wait_the_ball_is_the_shooters_and_it_says_how_many_are_left():
    match = two_shots()
    assert ball(match) == {"team_id": OWN, "since": 110, "why": "foul", "free_throws": {OWN: 2}, "then": RIVAL}
    match.score(OWN, 1, at=110)
    assert ball(match) == {"team_id": OWN, "since": 110, "why": "free_throw", "free_throws": {OWN: 1}, "then": RIVAL}


def test_after_the_last_free_throw_the_ball_is_the_rivals_if_it_goes_in_and_nobodys_if_not_regression():
    """Bug (#1446): it stayed with the shooter until the next line, and the last seconds of a game are free throws."""
    assert ball(two_shots().score(OWN, 1, at=110).score(OWN, 1, at=110)) == {"team_id": RIVAL, "since": 110, "why": "made_basket"}
    assert ball(two_shots().score(OWN, 1, at=110).miss(OWN, at=110, kind="ft")) == {"team_id": None, "since": 110, "why": "miss"}


@pytest.mark.parametrize("made", [True, False])
@pytest.mark.parametrize("kind", ["unsportsmanlike", "flagrant", "disruptive", "disqualifying"])
def test_after_a_foul_that_also_gives_the_ball_it_stays_with_the_shooter(kind, made):
    """In the archive the shooter's team plays next in 98 to 100 % of them, whether the last one goes in or not."""
    match = two_shots(kind).score(OWN, 1, at=110)
    assert ball(match)["then"] == OWN
    assert owner(match.score(OWN, 1, at=110) if made else match.miss(OWN, at=110, kind="ft")) == OWN


def test_the_turnover_feb_writes_after_an_unsportsmanlike_foul_does_not_end_the_trip_regression():
    """In half of the ones of 2025-26 the feed adds a turnover of who made it, between the foul and its free throws."""
    match = two_shots("unsportsmanlike").turnover(RIVAL, at=110)
    assert ball(match)["free_throws"] == {OWN: 2}
    assert owner(match.score(OWN, 1, at=110).score(OWN, 1, at=110)) == OWN


@pytest.mark.parametrize("fouler, bench", [(RIVAL, False), (OWN, False), (OWN, True)])
@pytest.mark.parametrize("kind", ["technical", "technical_2"])
def test_after_a_technical_the_ball_goes_back_to_who_had_it(fouler, bench, kind):
    kind = "technical" if bench else kind
    shooter = OWN if fouler == RIVAL else RIVAL
    match = Match().score(RIVAL, 2, at=100).foul(fouler, None if bench else "r1" if fouler == RIVAL else "p1", at=110, kind=kind, free_throws=1)
    assert ball(match) == {"team_id": shooter, "since": 110, "why": "foul", "free_throws": {shooter: 1}, "then": OWN}
    assert owner(match.score(shooter, 1, at=110)) == OWN


def test_the_disqualifying_foul_of_the_bench_with_one_free_throw_is_a_technical():
    """FEB calls «Descalificante» the technical that sends the coach off: 166 of 1,464 games have one, with one free throw, and the ball goes back."""
    assert owner(Match().score(RIVAL, 2, at=100).foul(OWN, None, at=110, kind="disqualifying", free_throws=1).score(RIVAL, 1, at=110)) == OWN


def test_a_technical_in_the_middle_of_a_trip_is_one_more_free_throw():
    match = two_shots().foul(RIVAL, "r2", at=110, kind="technical", free_throws=1)
    assert ball(match)["free_throws"] == {OWN: 3} and ball(match)["then"] == RIVAL
    assert owner(match.score(OWN, 1, at=110).score(OWN, 1, at=110)) == OWN
    assert owner(match.score(OWN, 1, at=110)) == RIVAL
    match = two_shots().foul(OWN, "p2", at=110, kind="technical", free_throws=1)                      # and of the shooter's team: one for each side of the court
    assert ball(match)["free_throws"] == {OWN: 2, RIVAL: 1} and owner(match) == OWN
    assert owner(match.score(RIVAL, 1, at=110)) == OWN
    assert owner(match.score(OWN, 1, at=110).score(OWN, 1, at=110)) == RIVAL


@pytest.mark.parametrize("last_made, ours_after", [(True, RIVAL), (False, None)])
def test_the_free_throws_of_a_technical_thrown_last_do_not_say_whose_ball_it_is_regression(last_made, ours_after):
    """The rules leave them for the end after some fights of the bench (FIBA 42.2.4) and the feed writes them in any order: the ball was given by the last line, as if the rival's were the ones in play."""
    match = two_shots().foul(OWN, "p2", at=110, kind="technical", free_throws=1).score(OWN, 1, at=110)
    match = match.score(OWN, 1, at=110) if last_made else match.miss(OWN, at=110, kind="ft")
    assert ball(match) == {"team_id": RIVAL, "since": 110, "why": "free_throw", "free_throws": {RIVAL: 1}, "then": ours_after}
    assert owner(match.score(RIVAL, 1, at=110)) == ours_after


@pytest.mark.parametrize("home_first", [True, False])
@pytest.mark.parametrize("code, name", [(163, "Personal TL Comp"), (168, "Antideportiva TL Comp"), (563, "Descalificante compensada")])
def test_two_penalties_that_cancel_each_other_leave_the_ball_where_it_was_regression(code, name, home_first):
    """FBCYL has a code for each (10 fouls in 1,116 games of the archive): the second one gave the ball to who suffered it."""
    game = json.loads(gzip.open(ROOT / "fixtures" / "fbcyl_game_ok.json.gz").read())
    at = next(i for i, move in enumerate(game["moves"]) if move["idMove"] == 93)                      # the first basket of the game
    teams = sorted({move["idTeam"] for move in game["moves"] if move["idTeam"]}, reverse=home_first)
    game["moves"] = game["moves"][:at + 1] + [{**game["moves"][at], "idTeam": team, "idMove": code, "move": f"{name}, 1a falta"} for team in teams]
    assert LiveEngine().update(to_feb_document(game))["ball"]["why"] == "made_basket"


def test_the_mark_of_a_disqualified_player_brings_nothing():
    """The scoresheet of FBCYL writes it after the sanction: the free throws that wait are the ones of the foul before."""
    assert ball(two_shots("disqualifying").foul(RIVAL, "r1", at=110, kind="disqualified")) == ball(two_shots("disqualifying"))


def test_an_and_one_has_one_free_throw_in_any_order_of_the_lines():
    basket_first = Match().score(OWN, 2, at=50).foul(RIVAL, "r1", at=50, free_throws=1)
    foul_first = Match().foul(RIVAL, "r1", at=50, free_throws=1).score(OWN, 2, at=50)
    for match in (basket_first, foul_first):
        assert ball(match)["free_throws"] == {OWN: 1} and owner(match) == OWN
        assert owner(match.score(OWN, 1, at=50)) == RIVAL


def test_when_the_feed_does_not_say_how_many_they_are_two_or_one_after_a_basket():
    """Primera Nacional Femenina writes «Falta» and nothing else."""
    match = Match().foul(RIVAL, "r1", at=50).score(OWN, 1, at=50)
    assert owner(match) == OWN
    assert owner(match.score(OWN, 1, at=50)) == RIVAL
    assert owner(Match().score(OWN, 2, at=50).foul(RIVAL, "r1", at=50).score(OWN, 1, at=50)) == RIVAL


@pytest.mark.parametrize("made", [True, False])
def test_a_third_free_throw_nobody_announced_is_one_more_and_not_the_first_of_two_regression(made):
    """A foul on a three-point shot of Primera Nacional Femenina. With the third one the trip began again: the ball stayed with the shooter, even after the rebound of its same second."""
    match = Match().foul(RIVAL, "r1", at=50).score(OWN, 1, at=50).score(OWN, 1, at=50)
    match = match.score(OWN, 1, at=50) if made else match.miss(OWN, at=50, kind="ft").rebound(RIVAL, at=50)
    assert owner(match) == RIVAL and "free_throws" not in ball(match)


def test_a_play_ends_the_trip_whose_length_was_a_guess_regression():
    """The free throw of an and-one written a second after its basket looks like the first of two: its rebound was taken for one more line of the stoppage."""
    match = Match().score(OWN, 2, at=50).foul(RIVAL, "r1", at=50).miss(OWN, at=51, kind="ft").rebound(RIVAL, at=51)
    assert ball(match) == {"team_id": RIVAL, "since": 51, "why": "rebound"}


def test_free_throws_nobody_wrote_are_forgotten_with_the_next_play():
    match = two_shots().score(RIVAL, 2, at=130)
    assert ball(match) == {"team_id": OWN, "since": 130, "why": "made_basket"}


def test_a_line_that_comes_late_does_not_move_the_ball_of_now_regression():
    """The feed writes a turnover of 20 seconds ago after the basket that followed it."""
    assert owner(Match().score(OWN, 2, at=120).late("turnover", RIVAL, at=100)) == RIVAL


def test_the_snapshot_is_a_copy_and_a_game_without_two_teams_has_no_ball():
    match = two_shots()
    ball(match)["free_throws"][OWN] = 9
    ball(match)["team_id"] = "x"
    assert ball(match)["free_throws"] == {OWN: 2} and owner(match) == OWN
    alone = LiveGame([(OWN, OWN)], {})
    alone.apply(Match().score(OWN, 2, at=10).events[0])
    assert alone.snapshot()["ball"] is None


# -- real games -------------------------------------------------------------------------------------------------------------------------


def feb_sample():
    from src.live_core.vectors import unwrap_extended_json
    return unwrap_extended_json(json.loads((ROOT.parent / "src" / "JSON_samples" / "feb_game.json").read_text(encoding="utf-8")))


def fbcyl(name):
    return to_feb_document(json.loads(gzip.open(ROOT / "fixtures" / f"{name}.json.gz").read()))


@pytest.mark.parametrize("document, wrong_at_most", [pytest.param(feb_sample, 4, id="FEB"), pytest.param(lambda: fbcyl("fbcyl_game_ok"), 0, id="FBCYL, acta completa"),
                                                     pytest.param(lambda: fbcyl("fbcyl_game_basic_acta_overtime"), 15, id="FBCYL, acta básica")])
def test_whoever_shoots_or_loses_the_ball_had_it_in_a_real_game(document, wrong_at_most):
    """Line by line of a whole game: before every shot and every turnover the ball is of the team that makes it, or nobody's. The wrong ones are lines the scoresheet wrote with the other
    team or never wrote (a basic one has no rebounds, and two baskets in a row of the same team)."""
    document = document()
    engine, lines = LiveEngine(), sorted(document["PLAYBYPLAY"]["LINES"], key=lambda line: int(line["num"]))
    before, right, wrong = None, 0, 0
    for upto, line in enumerate(lines, start=1):
        if line["action"] in ("shoot", "lose") and before and before["team_id"] and not before.get("free_throws"):
            right, wrong = right + (before["team_id"] == line["idTeam"]), wrong + (before["team_id"] != line["idTeam"])
        before = engine.update({**document, "PLAYBYPLAY": {"LINES": lines[:upto]}})["ball"]
    assert right >= 55 and wrong <= wrong_at_most
