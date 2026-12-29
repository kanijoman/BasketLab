"""The fouls as the FIBA rules in force since October 2026 tell and count them (issues #1451 and #1441).

The unsportsmanlike foul is gone: it is a disruptive or a flagrant one now, and a technical is of category 1 or 2. Two flagrant ones, two technicals of category 1 or one of each disqualify a player (41.4);
the disruptive and the category 2 do not add up. In the FEB games of 2026-27 nobody with two of the first played again (8 of 8 and 29 of 29) and 8 of 13 with two disruptive ones did.

A team is in the bonus after four fouls of its PLAYERS, of any kind, in a quarter (42.1.1), and an overtime goes on with the ones of the 4th (42.1.3). In the archive the count was wrong in 29 % of the
quarters of a team: it left out the offensive, disruptive and disqualifying ones, added the technicals of the bench and started every overtime at zero.

``fixtures/fbcyl_game_basic_acta_overtime.json.gz`` is a real men's game with overtime: 7015 gets a technical of category 2 and, later, two of category 1; 7004 a technical and a disruptive foul.
"""
import gzip
import json
from pathlib import Path

import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.clock import period_start
from src.live_core.engine import LiveEngine
from src.live_core.events import parse_line
from src.live_core.events_fbcyl import parse_move
from src.live_core.fbcyl_adapter import to_feb_document
from tests.builders import OWN, RIVAL, Match, by_id

FIXTURE = Path(__file__).parent / "fixtures" / "fbcyl_game_basic_acta_overtime.json.gz"
HOME, AWAY = "9001", "9002"


@pytest.fixture(scope="module")
def real_game():
    return to_feb_document(json.loads(gzip.open(FIXTURE).read()))


@pytest.fixture(scope="module")
def replay(real_game):
    """``(snapshot, alerts of the home team, alerts of the away team)`` after every line of the real game."""
    lines, engine = real_game["PLAYBYPLAY"]["LINES"], LiveEngine()
    benches = [AdviceEngine(own_team_id=own, rival_team_id=rival) for own, rival in ((HOME, AWAY), (AWAY, HOME))]
    return [(snapshot, *(bench.evaluate(snapshot) for bench in benches))
            for snapshot in (engine.update({**real_game, "PLAYBYPLAY": {"LINES": lines[:upto]}}) for upto in range(1, len(lines) + 1))]


def read(match):
    """The snapshot of a match as the engine sees it: from the words of its FEB document."""
    return LiveEngine().update(match.document())


def alerts(match, advice_id, own=OWN, rival=RIVAL):
    return by_id(AdviceEngine(own_team_id=own, rival_team_id=rival).evaluate(read(match)), advice_id)


# -- the kinds (#1451) ---------------------------------------------------------------------------------------------------------------------------------------------------

def foul_line(words, who="(EQUIPO) A. LOPEZ", player="p1"):
    return {"num": "1", "quarter": "1", "time": "05:00", "idTeam": "T1", "idPlayer": player, "action": "foul", "text": f"{who}: FALTA {words}", "deleted": None}


@pytest.mark.parametrize("word, kind", [
    ("Personal", "personal"), ("Doble", "personal"), ("Ofensiva", "offensive"), ("Disruptiva", "disruptive"), ("Flagrante", "flagrant"), ("Antideportiva", "unsportsmanlike"),
    ("Técnica", "technical"), ("Técnica Categoría 1", "technical"), ("Técnica Categoría 2", "technical_2"), ("TÃ©cnica CategorÃ­a 2", "technical_2"), ("T\ufffdcnica Categor\ufffda 1", "technical"),
    ("Descalificante", "disqualifying"), ("Enfrentamiento", "disqualified"), ("Descalificante sin falta de equipo", "disqualified"), ("Descalificado del partido", "disqualified"), ("Rara", "other"),
])
def test_every_word_of_the_feed_is_its_kind_of_foul(word, kind):
    """The eleven words FEB writes in the archive, with its accents broken too, the ones the FBCYL adapter adds and one that does not exist."""
    event = parse_line(foul_line(f"{word} (Faltas: 2. Faltas de equipo: 9). Tiros libres: 2"))
    assert (event.foul_type, event.pf_count) == (kind, 2)


@pytest.mark.parametrize("who, word, kind", [("(CLUB PERSONAL) A. LOPEZ", "Técnica", "technical"), ("(ESCUELA TÉCNICA) A. LOPEZ", "Ofensiva", "offensive")])
def test_the_name_of_the_team_or_the_player_says_nothing_of_the_foul_regression(who, word, kind):
    """A club of the archive has «PERSONAL» in its name: its 23 technical fouls (14 games) were personal ones, so their free throws opened a possession."""
    assert parse_line(foul_line(f"{word} (Faltas: 1. Faltas de equipo: 1)", who=who)).foul_type == kind


@pytest.mark.parametrize("code, kind", [(531, "personal"), (161, "personal"), (596, "personal"), (109, "offensive"), (166, "unsportsmanlike"), (570, "disruptive"), (571, "disruptive"),
                                        (537, "technical"), (565, "technical_2"), (566, "technical_2"), (549, "disqualifying"), (171, "disqualified"), (200, "disqualified")])
def test_every_code_of_fbcyl_is_its_kind_of_foul(code, kind):
    move = {"idTeam": 1, "actorId": 7, "actorName": "A B", "idMove": code, "move": f"{code}, 1a falta", "period": 1, "min": 9, "sec": 30}
    assert parse_move(move, 0).foul_type == kind


@pytest.mark.parametrize("kind, said", [("unsportsmanlike", "antideportiva"), ("flagrant", "flagrante"), ("technical", "técnica"),
                                        ("disruptive", None), ("technical_2", None), ("offensive", None), ("disqualifying", None), ("disqualified", None)])
@pytest.mark.parametrize("team", [OWN, RIVAL])
def test_only_a_sanction_that_adds_up_leaves_a_player_one_away_from_the_disqualification(team, kind, said):
    """«Otra más y queda descalificada» was false after a technical of category 2, and a flagrant foul was called by the name of one that no longer exists. Who is out already is not at risk."""
    found = alerts(Match().foul(team, "p1", at=100, kind=kind), "disqualification_risk")
    assert [f"tiene una falta {said}: otra más" in a.message for a in found] == ([True] if said else [])


@pytest.mark.parametrize("kinds, risk", [(("flagrant", "technical_2"), True), (("disruptive", "technical"), True), (("disruptive", "disruptive"), False), (("technical_2", "technical_2"), False),
                                         (("flagrant", "flagrant"), False), (("flagrant", "technical"), False), (("flagrant", "disqualifying"), False)])
def test_the_second_sanction_adds_up_only_with_one_of_its_own(kinds, risk):
    match = Match()
    for i, kind in enumerate(kinds):
        match.foul(OWN, "p1", at=100 * (i + 1), kind=kind)
    assert bool(alerts(match, "disqualification_risk")) is risk


def test_the_real_game_says_the_risk_of_each_player_at_the_foul_that_brings_it_regression(replay):
    """7015 was at risk since his technical of category 2 (3rd quarter, 8:31) and, with the first of category 1, already out: nobody was told when he was really one away (4th quarter, 5:45)."""
    said = [(snapshot["period"], snapshot["remaining"], alert.evidence["player_id"]) for snapshot, home, _ in replay for alert in home if alert.id == "disqualification_risk"]
    assert said == [(2, 74, "7004"), (3, 77, "7002"), (4, 345, "7015")]


# -- the team fouls of the bonus (#1441) --------------------------------------------------------------------------------------------------------------------------------

def three_and_one_more(kind, player="p4"):
    match = Match()
    for i in range(1, 4):
        match.foul(OWN, f"p{i}", at=60 * i)
    return match.foul(OWN, player, at=240, kind=kind)


@pytest.mark.parametrize("kind", ["personal", "offensive", "technical", "technical_2", "unsportsmanlike", "flagrant", "disruptive", "disqualifying"])
def test_the_fourth_foul_of_the_players_announces_the_bonus_whatever_its_kind_regression(kind):
    match = three_and_one_more(kind)
    [own], [rival] = alerts(match, "team_fouls_bonus"), alerts(match, "rival_near_bonus", own=RIVAL, rival=OWN)
    assert own.message == "Equipo con 4 faltas en el periodo: el rival entra en bonus con la siguiente."
    assert rival.message == "Rival con 4 faltas de equipo en el periodo: su siguiente falta da tiros libres."


@pytest.mark.parametrize("kind, player", [("technical", None), ("disqualifying", None), ("disqualified", "p4")])
def test_a_technical_of_the_bench_or_a_fight_does_not_count_for_the_bonus_regression(kind, player):
    """36.3.1 and 40.3.4. FEB writes the technical of a coach as «Técnica» and the one of the bench as «Descalificante», both without a player."""
    match = three_and_one_more(kind, player)
    assert not alerts(match, "team_fouls_bonus") and not alerts(match, "rival_near_bonus", own=RIVAL, rival=OWN)
    assert read(match)["teams"][OWN]["fouls_by_period"] == {"1": 3}


def test_the_real_game_counts_the_team_fouls_of_every_period_regression(replay):
    """The moves of the players in the scoresheet, without the mark of the disqualified: it has an offensive foul, disruptive ones and a technical of a coach."""
    teams = replay[-1][0]["teams"]
    assert teams[HOME]["fouls_by_period"] == {"1": 3, "2": 4, "3": 6, "4": 5, "5": 5}
    assert teams[AWAY]["fouls_by_period"] == {"1": 6, "2": 4, "3": 7, "4": 8, "5": 2}


def into_overtime(fouls, periods=(4,), now=5):
    """``fouls`` of each team in each of ``periods`` and a drawn game, 2:20 into the period ``now``."""
    match = Match()
    for period in periods:
        for i in range(fouls):
            match.foul(OWN, f"p{period}{i}", at=period_start(period) + 20 * i + 5).foul(RIVAL, f"r{period}{i}", at=period_start(period) + 20 * i + 15)
    return match.score(OWN, 2, at=period_start(now) + 120).score(RIVAL, 2, at=period_start(now) + 140)


@pytest.mark.parametrize("fouls, own_says, rival_says", [
    (4, "el rival entra en bonus con la siguiente.", "su siguiente falta da tiros libres."),
    (5, "el rival ya está en bonus, evitar faltas.", "ya estamos en bonus, atacar el aro."),
])
def test_an_overtime_starts_with_the_fouls_of_the_4th_quarter_regression(fouls, own_says, rival_says):
    match = into_overtime(fouls)
    [own], [rival] = alerts(match, "team_fouls_bonus"), alerts(match, "rival_near_bonus")
    assert own.message == f"Equipo con {fouls} faltas desde el 4.º cuarto: {own_says}"
    assert rival.message == f"Rival con {fouls} faltas de equipo desde el 4.º cuarto: {rival_says}"


def test_the_second_overtime_goes_on_with_the_ones_of_the_first_too():
    [own] = alerts(into_overtime(2, periods=(4, 5), now=6), "team_fouls_bonus")
    assert own.evidence["team_fouls"] == 4


@pytest.mark.parametrize("fouls, periods, now", [(3, (4,), 5), (4, (3,), 4), (4, (3,), 5)])
def test_the_fouls_of_the_quarters_before_are_left_behind(fouls, periods, now):
    assert not alerts(into_overtime(fouls, periods, now), "team_fouls_bonus")


def test_the_briefing_of_the_overtime_says_the_fouls_that_count():
    [briefing] = alerts(into_overtime(3), "closing_briefing")
    assert "faltas de equipo desde el 4.º cuarto: 3 propias y 3 del rival" in briefing.message
    assert briefing.evidence["fouls"] == {OWN: 3, RIVAL: 3}


def test_the_briefing_of_the_4th_quarter_says_the_ones_of_the_quarter():
    match = into_overtime(3, periods=(3, 4), now=4)
    match.score(OWN, 2, at=period_start(5) - 100)
    [briefing] = alerts(match, "closing_briefing")
    assert "faltas de equipo en el periodo: 3 propias y 3 del rival" in briefing.message
