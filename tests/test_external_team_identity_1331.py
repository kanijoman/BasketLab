"""#1331: NCAA (and every external source) puts the team in the box of the team (``BOXSCORE.TEAM[i].id/name``), not in its ``TOTAL`` as FEB does.

What read the team from ``TOTAL`` found none: the player rows were published without ``team_id`` and ``team_name`` (the web filters a conference by ``team_id``, so Individual showed nothing) and the team
discovery of the services skipped the teams (no ``teamCode`` either), so the possessions table had no ``team_id``. Real game: Washington State against Gonzaga (401829197).
"""
from test_external_ncaa_rows import payload, doc

from src.utils.team_utils import _collect_feb_teams


def test_player_rows_of_ncaa_carry_the_team_of_each_player_regression():
    out = payload("game_mens_401829197")
    teams = {r["team_id"]: r["team_name"] for r in out["team_rows"]}
    assert out["player_rows"]
    assert {(r.get("team_id"), r.get("team_name")) for r in out["player_rows"]} == set(teams.items())


def test_team_discovery_finds_the_teams_of_an_ncaa_game_regression():
    found = {}
    _collect_feb_teams([doc("game_mens_401829197")], found)
    assert {(t["id"], t["name"]) for t in found.values()} == {("ncaa:265", "Washington State Cougars"), ("ncaa:2250", "Gonzaga Bulldogs")}
