"""The assist connections of the external sources (#1101, point 1): their play by play already has the assists, as FEB writes them (an ``assist`` line right after the made
basket, same clock), but their lines carry only ``idTeam``, not the ``team`` slot (``1``/``2``) of FEB's lines, and ``assist_links`` read the team of a line from the slot:
no basket was ever recognised and every assist stayed unlinked (26 of 26 in the real NCAA game). Real games of ``tests/fixtures``: an NCAA one and a EuroLeague one (whose
lines are written by the FIBA writer, the same as ACB's).
"""
import pytest
from euroleague_helpers import read_game
from ncaa_helpers import fixture

from src.external.euroleague_canonical import to_canonical as euroleague_canonical
from src.external.ncaa_canonical import to_canonical as ncaa_canonical
from src.external.ncaa_page import parse_summary
from src.services.assist_links import extract_links

NCAA_ENTRY = {"competition": "D1 Men", "season_value": "2025", "season_label": "2025/2026", "gender": "M", "conference": "WCC"}
EUROLEAGUE_ENTRY = {"competition": "EuroLeague", "season_value": "2025", "season_label": "2025/2026", "league": "euroleague", "gender": "M", "euroleague": {"competition": "E"}}


def _ncaa():
    return ncaa_canonical(parse_summary(fixture("game_mens_401829197")), NCAA_ENTRY, {})


def _euroleague():
    return euroleague_canonical(read_game("E2025_1", "games_E2025", 1), EUROLEAGUE_ENTRY)


@pytest.mark.parametrize("build", [_ncaa, _euroleague], ids=["ncaa", "euroleague"])
def test_every_assist_of_an_external_game_links_its_passer_to_the_basket_regression(build):
    """Every assist that comes right after a made field goal of its team is linked to it; the others (the EuroLeague, as FIBA, credits an assist to free throws, with no
    basket) stay unlinked and counted apart, as in FEB."""
    doc = build()
    links = extract_links(doc, False)
    lines = sorted(doc["PLAYBYPLAY"]["LINES"], key=lambda line: int(line.get("num") or 0))
    after_a_basket = sum(1 for before, line in zip(lines, lines[1:]) if line.get("action") == "assist" and before.get("action") == "shoot"
                         and "ANOTADO" in before.get("text", "") and before.get("idTeam") == line.get("idTeam"))
    assists = sum(1 for line in lines if line.get("action") == "assist")
    team_of = {str(p["id"]): str(t["id"]) for t in doc["BOXSCORE"]["TEAM"] for p in t["PLAYER"]}
    assisted = [b for b in links.baskets if b["passer"]]
    assert after_a_basket > 0 and len(assisted) == after_a_basket and len(assisted) + links.unlinked_assists == assists
    assert all(team_of[b["passer"]] == team_of[b["scorer"]] == b["team_id"] for b in assisted)


def test_the_baskets_of_an_external_game_have_the_zone_of_their_shot():
    """The NCAA game has its shot chart: the baskets find their shot (same period, clock, team and player) and so their zone."""
    links = extract_links(_ncaa(), False)
    assert links.baskets and sum(1 for b in links.baskets if b["zone"]) >= 0.9 * len(links.baskets)
