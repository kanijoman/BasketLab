"""The fouls of the FBCYL competitions with a basic scoresheet (issue #1439).

Only Primera Nacional Femenina writes a player's foul as «Falta, 3a falta». Every other competition (973 of the 1,116 games of the archive) writes one move per penalty: «Personal, 1a falta»,
«Personal 2 tiros libres, 3a falta»... and the adapter left them as ``other``: the engine saw 8 % of their fouls, so no bonus, no foul trouble and «0 propias y 0 del rival» in the finish.

``fixtures/fbcyl_game_basic_acta_overtime.json.gz`` is a REAL men's senior game with overtime (84-93) and ten kinds of foul; its names, ids and date are made up.
"""
import gzip
import json
from pathlib import Path

import pytest

from src.live_core.advice import AdviceEngine
from src.live_core.engine import LiveEngine
from src.live_core.events import parse_line
from src.live_core.events_fbcyl import parse_move, parse_moves
from src.live_core.fbcyl_adapter import from_streaming, to_feb_document

FIXTURE = Path(__file__).parent / "fixtures" / "fbcyl_game_basic_acta_overtime.json.gz"
HOME, AWAY = "9001", "9002"


@pytest.fixture(scope="module")
def raw():
    return json.loads(gzip.open(FIXTURE).read())


def official_fouls(raw):
    """``{licence: fouls}`` of the box score, by the licence the engine knows a player by."""
    licence = {m["actorId"]: str(m["licenseId"]) for m in raw["moves"] if m["actorId"]}
    return {licence[p["actorId"]]: p["data"].get("faults", 0) for t in raw["stats"]["teams"] for p in t["players"] if p["actorId"] in licence}


def fouls_of(document):
    return {pid: p["pf"] for pid, p in LiveEngine().update(document)["players"].items()}


def test_every_player_has_the_fouls_of_the_scoresheet_regression(raw):
    official = official_fouls(raw)
    assert sum(official.values()) == 52
    fouls = fouls_of(to_feb_document(raw))
    assert {pid: fouls[pid] for pid in official} == official


def test_they_are_the_same_followed_live_whatever_the_language_of_the_words(raw):
    """The streaming service writes the moves in Catalan and the site has no words at all for the newest types: the ``idMove`` decides."""
    body = {**raw["stats"], "matchTime": {"minute": 0, "second": 0}, "uuid": raw["uuid"]}
    foreign = [{**m, "move": f"{m['idMove']}" + (f", {m['move'].split(', ')[1]}" if ", " in m["move"] else "")} for m in raw["moves"]]
    assert fouls_of(from_streaming({**body, "moves": foreign})) == fouls_of(to_feb_document(raw))


def test_the_bonus_is_announced_in_every_quarter_that_reaches_it(raw):
    """The alert that never came in these competitions. The home team makes 3, 4, 6 and 5 fouls in the four quarters: it reaches the bonus in the last three."""
    document = to_feb_document(raw)
    lines, engine, advice, periods = document["PLAYBYPLAY"]["LINES"], LiveEngine(), AdviceEngine(own_team_id=HOME, rival_team_id=AWAY), set()
    for upto in range(1, len(lines) + 1):
        snapshot = engine.update({**document, "PLAYBYPLAY": {"LINES": lines[:upto]}})
        periods |= {snapshot["period"] for a in advice.evaluate(snapshot) if a.id == "team_fouls_bonus"}
    assert periods & {1, 2, 3, 4} == {2, 3, 4}


def test_the_two_readers_of_the_feed_agree_on_every_foul(raw):
    """``events_fbcyl`` (the web's play-by-play) and the adapter (the live engine) read the same moves: the same fouls, of the same type, at the same second."""
    live = [e for e in map(parse_line, to_feb_document(raw)["PLAYBYPLAY"]["LINES"]) if e.kind == "foul"]
    web = [e for e in parse_moves(raw["moves"]) if e.kind == "foul"]
    assert len(live) == 53                                                   # 52 of the players and one of a coach
    assert [(e.period, e.remaining, e.foul_type, bool(e.player_id)) for e in live] == [(e.period, e.remaining, e.foul_type, bool(e.player_id)) for e in web]


def move(code, text, actor=7, **extra):
    return {"idTeam": 1, "actorId": actor, "actorName": "A B" if actor else "", "idMove": code, "move": text, "period": 1, "min": 9, "sec": 30, "score": "0-0", "teamAction": not actor, **extra}


def lines_of(*moves):
    teams = [{"teamIdIntern": 1, "teamIdExtern": 10, "name": "A", "players": [], "data": {}}, {"teamIdIntern": 2, "teamIdExtern": 20, "name": "B", "players": [], "data": {}}]
    document = to_feb_document({"uuid": "u", "moves": list(moves), "stats": {"localId": 1, "visitId": 2, "periodDurationList": [10, 10, 10, 10], "teams": teams}})
    return [line for line in document["PLAYBYPLAY"]["LINES"] if line["action"] != "period"]


PLAYER_FOULS = [(159, "Personal, 1a falta"), (160, "Personal 1 tiro libre, 1a falta"), (161, "Personal 2 tiros libres, 1a falta"), (162, "Personal 3 tiros libres, 1a falta"),
                (163, "Personal TL Comp, 1a falta"), (596, "Falta de servicio, 1a falta"), (531, "Falta, 1a falta"), (109, "Falta en ataque, 1a falta"),
                (165, "Antideportiva 1 tiro libre, 1a falta"), (166, "Antideportiva 2 tiros libres, 1a falta"), (168, "Antideportiva TL Comp, 1a falta"),
                (173, "Técnica compensada, 1a falta"), (537, "Falta técnica 1 tiro libre, 1a falta"), (538, "Falta técnica 2 tiros libres, 1a falta"),
                (549, "Descalificante 2 tiros libres, 1a falta"), (563, "Descalificante compensada, 1a falta"), (171, "Descalificante sin falta de equipo, 1a falta"),
                (565, "565, 1a falta"), (566, "566, 1a falta"), (570, "570, 1a falta"), (571, "571, 1a falta"), (999, "999, 1a falta")]


@pytest.mark.parametrize("code, text", PLAYER_FOULS, ids=[str(c) for c, _ in PLAYER_FOULS])
def test_every_code_of_a_foul_is_a_foul_of_its_player_in_the_two_readers(code, text):
    """The codes seen in the archive, and one that does not exist yet: a move that counts a foul of a player («999, 1a falta») is a foul even if nobody knows its type."""
    line = lines_of(move(code, text))[0]
    event = parse_line(line)
    assert (line["action"], event.kind, event.player_id, event.pf_count) == ("foul", "foul", "7", 1)
    assert parse_move(move(code, text), 0).kind == "foul"


@pytest.mark.parametrize("code, text, who, penalty", [(540, "Técnica entrenador 1 tiro libre", "Entrenador", 1), (543, "Técnica entrenador compensada", "Entrenador", None),
                                                      (544, "Técnica banquillo 1 tiro libre", "Banquillo", 1), (545, "Técnica banquillo 2 tiros libres", "Banquillo", 2),
                                                      (547, "Técnica banquillo compensada", "Banquillo", None)])
def test_a_technical_of_the_bench_is_nobodys_foul_and_says_who_as_feb_does(code, text, who, penalty):
    line = lines_of(move(code, text, actor=0))[0]
    event = parse_line(line)
    assert (event.kind, event.foul_type, event.player_id) == ("foul", "technical", None)
    assert line["text"] == f"(A) {who}: FALTA Técnica." + ("" if penalty is None else f" Tiros libres: {penalty}")


@pytest.mark.parametrize("code, text, penalty", [(531, "Falta, 1a falta", None), (159, "Personal, 1a falta", 0), (160, "Personal 1 tiro libre, 1a falta", 1), (161, "Personal 2 tiros libres, 1a falta", 2),
                                                 (162, "Personal 3 tiros libres, 1a falta", 3), (163, "Personal TL Comp, 1a falta", None), (109, "Falta en ataque, 1a falta", 0),
                                                 (537, "Falta tècnica 1 tir lliure, 1a falta", 1), (571, "571, 1a falta", 2), (565, "565, 1a falta", 1), (999, "999, 1a falta", None)])
def test_a_foul_says_its_free_throws_as_feb_does_when_its_code_does(code, text, penalty):
    """#1446: who has the ball after a foul depends on them. Primera Nacional Femenina writes 531 «Falta» for every foul, and nobody says it; a penalty that cancels another one is not a foul without
    free throws, which gives the ball to who suffers it."""
    line = lines_of(move(code, text))[0]
    assert parse_line(line).free_throws == penalty
    assert line["text"].endswith(").") if penalty is None else line["text"].endswith(f"). Tiros libres: {penalty}")


@pytest.mark.parametrize("code, text", [(110, "Falta recibida"), (178, "Salto ganado"), (106, "Pérdida"), (113, "Tiempo muerto"), (100, "Mate")])
def test_what_is_not_a_foul_of_who_makes_it_is_not_one(code, text):
    assert all(parse_line(line).kind != "foul" for line in lines_of(move(code, text)))
    assert parse_move(move(code, text), 0).kind != "foul"


def test_the_sixth_foul_the_feed_counts_with_another_word_is_counted(raw):
    """From the sixth on the feed stops writing «Na falta» and writes «6foul» (a player disqualified with five)."""
    texts = [line["text"] for line in to_feb_document(raw)["PLAYBYPLAY"]["LINES"] if "Faltas: 6." in line["text"]]
    assert len(texts) == 1
