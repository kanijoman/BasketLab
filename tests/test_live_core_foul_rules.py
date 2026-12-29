"""The fouls as the FIBA rules in force since October 2026 tell and count them (issues #1451 and #1441).

The unsportsmanlike foul is gone: it is a disruptive or a flagrant one now, and a technical is of category 1 or 2. Two flagrant ones, two technicals of category 1 or one of each disqualify a player (41.4);
the disruptive and the category 2 do not add up. In the FEB games of 2026-27 nobody with two of the first played again (8 of 8 and 29 of 29) and 8 of 13 with two disruptive ones did.

``fixtures/fbcyl_game_basic_acta_overtime.json.gz`` is a real men's game with overtime: 7015 gets a technical of category 2 and, later, two of category 1; 7004 a technical and a disruptive foul.
"""
import gzip
import json
from pathlib import Path

import pytest

from src.live_core.advice import AdviceEngine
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
