"""A basic scoresheet writes shots, fouls, substitutions and timeouts, and nothing else (issue #1440).

973 of the 1,116 FBCYL games stored have no rebound, assist, steal or block, and no turnover but the one of an offensive foul: every competition but Primera Nacional Femenina. The
engine read zeros and spoke about them: «Juego estático: 0 asistencias en 17 canastas» 146 times in 80 games of 1ª División masculina, always false. Nothing in the document says which
scoresheet it is; the match does: in the 6,138 full ones of the archive (FEB and FBCYL) the first rebound comes after 13 shots at most.
"""
import gzip
import json
from pathlib import Path

import pytest

from builders import OWN, RIVAL, Match, by_id
from src.live_core.advice import AdviceEngine
from src.live_core.engine import LiveEngine
from src.live_core.fbcyl_adapter import to_feb_document
from src.live_core.postmatch import build_report
from src.live_core.vectors import unwrap_extended_json

ROOT = Path(__file__).resolve().parent
HOME, AWAY = "9001", "9002"
NOT_WRITTEN = {"static_offense", "own_orb_player", "turnover_streak", "rival_orb_window", "points_off_turnovers", "rival_turnovers"}


def basic_game():
    return to_feb_document(json.loads(gzip.open(ROOT / "fixtures" / "fbcyl_game_basic_acta_overtime.json.gz").read()))


def replay(document, advice):
    """``(snapshot, alerts, analysis)`` after every line of a real game, as the app follows it."""
    engine, lines = LiveEngine(), document["PLAYBYPLAY"]["LINES"]
    for upto in range(1, len(lines) + 1):
        snapshot = engine.update({**document, "PLAYBYPLAY": {"LINES": lines[:upto]}})
        yield snapshot, advice.evaluate(snapshot), advice.analyze(snapshot)


def shots(snapshot):
    return sum(t["stats"]["fg2a"] + t["stats"]["fg3a"] for t in snapshot["teams"].values())


@pytest.mark.parametrize("own, rival", [(HOME, AWAY), (AWAY, HOME)])
def test_a_real_match_is_never_told_what_its_scoresheet_does_not_write_regression(own, rival):
    """A real men's senior game (84-93 with overtime), from both benches: it said «0 asistencias en 10 canastas» in the first quarter and again after the break."""
    seen = []
    for snapshot, alerts, analysis in replay(basic_game(), AdviceEngine(own_team_id=own, rival_team_id=rival)):
        assert not {a.id for a in alerts} & NOT_WRITTEN
        assert not {lever["id"] for lever in analysis["win_levers"]} & {"tov", "orb"}
        seen.append((shots(snapshot) >= 20, analysis.get("scoresheet")))
    assert set(seen) == {(False, None), (True, "basic")}


def real_full_games():
    """A FEB game and the two of Primera Nacional Femenina, with every statistic."""
    yield "feb", unwrap_extended_json(json.loads((ROOT.parent / "src" / "JSON_samples" / "feb_game.json").read_text(encoding="utf-8")))
    for name in ("fbcyl_game_ok", "fbcyl_game_incomplete_box"):
        yield name, to_feb_document(json.loads(gzip.open(ROOT / "fixtures" / f"{name}.json.gz").read()))


@pytest.mark.parametrize("name, document", list(real_full_games()), ids=lambda v: v if isinstance(v, str) else "")
def test_a_full_scoresheet_is_not_taken_for_a_basic_one_at_any_moment(name, document):
    own, rival = (str(t["id"]) for t in document["HEADER"]["TEAM"])
    lines = sorted(document["PLAYBYPLAY"]["LINES"], key=lambda line: int(line["num"]))
    kinds = {analysis.get("scoresheet") for _, _, analysis in replay({**document, "PLAYBYPLAY": {"LINES": lines}}, AdviceEngine(own_team_id=own, rival_team_id=rival))}
    assert kinds == {None}


def a_quarter(rebounds: bool, own_offensive_fouls: int = 5) -> Match:
    """Ten minutes in which both teams miss as much as they score and we make ``own_offensive_fouls`` offensive fouls, each with its turnover; ``rebounds``: whether anybody writes them."""
    match, at = Match(), 0
    for turn in range(18):
        for team in (OWN, RIVAL):
            at += 14
            if turn % 2:
                match.score(team, 2, at=at)
            else:
                match.miss(team, at=at)
                if rebounds:
                    match.rebound(RIVAL if team == OWN else OWN, at=at + 1)
        if turn < own_offensive_fouls:
            match.turnover(OWN, at=at + 2)
    return match


def said(match: Match):
    advice = match.engine()
    alerts = advice.evaluate(match.snapshot()) + advice.evaluate(match.period_end(1).snapshot())
    [summary] = by_id(alerts, "period_summary")
    return {a.id for a in alerts}, summary.evidence["keys"], [a.evidence["lever"] for a in by_id(alerts, "four_factors_lever")], advice.analyze(match.snapshot())["four_factors"]


def test_the_turnovers_of_the_offensive_fouls_are_not_the_turnovers_of_a_team():
    """The same quarter with and without the rebounds. With them the five turnovers are the story; without them nobody writes the others, so «perdemos el 21 % frente al 0 %» compares nothing."""
    _, keys, levers, factors = said(a_quarter(rebounds=True))
    assert ("turnovers" in keys, levers, factors.get("missing")) == (True, ["tov"], None)
    ids, keys, levers, factors = said(a_quarter(rebounds=False))
    assert not ids & NOT_WRITTEN
    assert (set(keys) & {"turnovers", "rival_orb", "cause"}, levers, factors["missing"]) == (set(), [], ["tov", "orb"])
    assert factors["contributions"]["tov"] == factors["contributions"]["orb"] == 0


def test_the_first_rebound_says_it_is_a_full_one():
    """Somebody who starts to write them late: from the first one the zeros are zeros."""
    match = a_quarter(rebounds=False)
    assert match.engine().analyze(match.snapshot())["scoresheet"] == "basic"
    match.miss(OWN, at=560).rebound(RIVAL, at=561)
    assert "scoresheet" not in match.engine().analyze(match.snapshot())


def a_player(**rates):
    return {"rates": {"orb40": 0.0, "drb40": 0.0, "tov40": 0.4, **rates}}


@pytest.mark.parametrize("own, rival, expected", [
    ({"p1": a_player()}, {"r1": a_player()}, "basic"),                       # a whole season without a rebound: it is how this competition writes
    ({"p1": a_player()}, {"r1": a_player(drb40=3.1)}, None),                 # somebody has one
    ({}, {}, None),                                                          # the first match of the season: nothing to say yet
])
def test_the_season_of_the_package_says_it_before_the_match_can(own, rival, expected):
    advice = Match().engine(baselines=own, rival_baselines=rival)
    match = Match().score(OWN, 2, at=20)
    assert advice.analyze(match.snapshot()).get("scoresheet") == expected
    match.miss(RIVAL, at=40).rebound(OWN, at=41)
    assert advice.analyze(match.snapshot()).get("scoresheet") is None


def test_the_report_of_the_match_leaves_out_what_was_not_written():
    basic, full = (build_report(a_quarter(rebounds).period_end(1).document(), OWN) for rebounds in (False, True))
    told = " ".join(basic["went_well"] + basic["to_improve"] + basic["match"]["periods"][0]["keys"])
    assert (basic["scoresheet"], "Pérdidas" in told, "Rebote" in told) == ("basic", False, False)
    assert "scoresheet" not in full and "Pérdidas" in " ".join(full["to_improve"])
