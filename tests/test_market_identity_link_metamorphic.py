"""Metamorphic test of the link of an external player to a person of FEB (#1183): adding people who have nothing to do with a player never changes his link, turns a ``linked`` into another one or
moves a candidate of a ``review``. The rule of the link (same birth AND two words of the name in common, a single candidate) is tested case by case in ``test_market_identity_link``; this is the
property that it is local: only a person who could be the player can change what is said of him. The players are the REAL ones of the FIBA fixture."""
import gzip
from pathlib import Path

import pytest

from src.external.fiba_canonical import to_canonical
from src.external.fiba_page import parse_game
from src.market.identity_link import external_players, link_players

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "fiba"


@pytest.fixture(scope="module")
def players():
    return external_players([to_canonical(parse_game(gzip.decompress((FIXTURES / "125809.flight.gz").read_bytes()).decode("utf-8")))])


def feb_row(player, person_id, name=None, birth=None):
    return {"person_id": f"feb:{person_id}", "name": name or f"{player['name'].upper()} SEGUNDO", "birth": birth or player["birth"], "season": "2025", "team_id": "1"}


def base_rows(players):
    """A player who links, one with a single word in common (review), one with two people of FEB that fit (review) and one nobody matches."""
    linked, one_word, twins = players[0], players[1], players[2]
    first = one_word["name"].upper().split()[0]
    return [
        feb_row(linked, 1001),
        feb_row(one_word, 1002, name=f"{first} OTRO APELLIDO"),
        feb_row(twins, 1003), feb_row(twins, 1004, name=f"{twins['name'].upper()} TERCERO"),
    ]


def noise(players):
    """People of FEB who cannot be any of the players: other births, the SAME birth with a name that shares no word (the common case: 80 % of the foreigners share a birth with somebody) and the same name with another birth."""
    births = {p["birth"] for p in players}
    other_births = [feb_row(players[0], 5000 + i, name=f"ZZQX{i} WVUT{i} KLMN{i}", birth=f"1970-01-{i % 28 + 1:02d}") for i in range(20) if f"1970-01-{i % 28 + 1:02d}" not in births]
    same_birth = [feb_row(p, 6000 + i, name=f"ZZQX{i} WVUT{i}") for i, p in enumerate(players)]
    same_name = [feb_row(p, 7000 + i, birth="1960-06-06") for i, p in enumerate(players)]           # the very name of the player, another birth: not him
    return other_births + same_birth + same_name


def test_unrelated_people_of_feb_change_no_link(players):
    rows = base_rows(players)
    before = link_players(rows, players)
    assert {l["status"] for l in before} == {"linked", "review"}              # the three situations are there: the test would be empty without them
    assert link_players(rows + noise(players), players) == before
    assert link_players(noise(players) + rows, players) == before             # nor does the place where they are added


def test_unrelated_external_players_change_no_link_and_get_none(players):
    rows = base_rows(players)
    before = link_players(rows, players[:3])
    strangers = [{"id": f"fiba:9{i}", "name": f"Qqzx{i} Wwvu{i}", "birth": f"1971-02-{i + 1:02d}"} for i in range(10)]
    after = link_players(rows, players[:3] + strangers)
    assert after == before and not [l for l in after if l["external"].startswith("fiba:9")]
