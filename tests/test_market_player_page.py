"""The page of a player of FEB (#1412): the name, the birth and the nationality of who is on no roster any more.

``https://baloncestoenvivo.feb.es/jugador/<team>/<player>`` says each thing in a ``.nodo`` with its label. The first test reads a real page (``feb_player_216888_950692.html.gz``); the others are synthetic, with its markup
and invented players: the real ones have minors and do not belong in a public repository. The network is the only fake.
"""
import gzip
from html import escape
from pathlib import Path

import pytest
import requests

from src.market.player_page import BLANK, GONE, fetch_player, parse_player

REAL = Path(__file__).parent / "fixtures" / "feb_player_216888_950692.html.gz"


def page(name="PRUEBA UNO, ANA", **said):
    """A player page: ``said`` replaces what its nodes say, by label."""
    nodes = {"Temporada": "2024/2025", "Competicion": "L.F.-2", "Puesto": "-", "Altura": "- cm", "Peso": "- Kg", "Fecha Nacimiento": "01/02/2004", "Nacionalidad": "ESPAÑA", **said}
    info = "".join(f'<div class="nodo">\n<span class="label">{escape(k)}</span>\n<span class="string">{escape(v)}      </span></div>' for k, v in nodes.items())
    return (f'<html><head><meta charset="utf-8"></head><body><div class="box-jugador"><div class="jugador"><div class="dorsal">\n 3\n</div><div class="nombre">{escape(name)}</div></div>'
            f'<div class="info">{info}</div></div></body></html>').encode("utf-8")


class _Response:
    def __init__(self, content=b"", status=200):
        self.content, self.status_code = content, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_a_real_page_is_the_row_a_roster_would_have():
    row = parse_player(gzip.open(REAL, "rb").read(), "950692")
    assert row == {"team_id": "950692", "name": "SERGI COSTA I VÁZQUEZ", "formacion": None, "birth": "1996-09-04", "nationality": "ESPAÑA", "position": "Base", "dorsal": None, "height": 190}


@pytest.mark.parametrize("written, name", [
    ("PRUEBA UNO, ANA", "ANA PRUEBA UNO"),                          # as the page writes it, and as the rosters do
    ("PRUEBA UNO , ANA MARÍA", "ANA MARÍA PRUEBA UNO"),
    ("PRUEBA", "PRUEBA"),                                           # no comma: nothing says which word is the given name
    ("PRUEBA UNO,", "PRUEBA UNO"),
])
def test_the_name_is_written_as_in_the_rosters_the_given_name_first(written, name):
    assert parse_player(page(written), "10")["name"] == name


@pytest.mark.parametrize("said, birth", [
    ("01/02/2004", "2004-02-01"), ("01/02/2004 Santiago de Compostela (A Coruña)", "2004-02-01"), ("", None), ("-", None), ("31/02/2004", None)])
def test_the_birth_may_carry_the_birthplace_and_what_is_not_a_date_is_unknown(said, birth):
    assert parse_player(page(**{"Fecha Nacimiento": said}), "10")["birth"] == birth


def test_what_the_page_leaves_empty_is_unknown_never_a_guess():
    row = parse_player(page(Nacionalidad=""), "10")
    assert (row["position"], row["height"], row["nationality"]) == (None, None, None)
    assert (row["formacion"], row["dorsal"]) == (None, None)        # the page does not say the first, and the second is the shirt of today, not the one of the season


@pytest.mark.parametrize("html, said", [
    (b"", None), (b"<html><body><h1>Mantenimiento</h1></body></html>", None),       # not the page of a player
    (page(name=""), BLANK), (page(name=" , "), BLANK)])                              # the one of a team that gave him up: the team and its season, and nothing of him
def test_a_page_that_names_nobody_is_blank_when_it_is_the_one_of_a_player(html, said):
    assert parse_player(html, "10") == said


class TestFetch:
    def test_it_asks_for_the_player_in_the_team_he_played_in(self):
        asked = []
        row = fetch_player("10", "77", get=lambda url, **_: asked.append(url) or _Response(page()))
        assert asked == ["https://baloncestoenvivo.feb.es/jugador/10/77"] and row["name"] == "ANA PRUEBA UNO" and row["team_id"] == "10"

    def test_a_404_is_an_id_that_feb_retired_and_not_a_failure(self):
        assert fetch_player("10", "77", get=lambda url, **_: _Response(status=404)) is GONE

    def test_a_page_with_nothing_of_the_player_is_an_answer_too(self):
        assert fetch_player("10", "77", get=lambda url, **_: _Response(page(name=""))) is BLANK

    @pytest.mark.parametrize("answer", [_Response(status=500), _Response(status=403), _Response(b"<html><body>Mantenimiento</body></html>")])
    def test_an_error_or_another_page_is_unknown_so_it_is_asked_again(self, answer):
        assert fetch_player("10", "77", get=lambda url, **_: answer) is None

    def test_no_network_is_unknown_too(self):
        def get(url, **_):
            raise OSError("no route")
        assert fetch_player("10", "77", get=get) is None

    def test_the_log_does_not_say_which_player_regression(self, caplog):
        """The logs of the workflows are public and some players are minors: the error of ``requests`` has the whole address of the page."""
        response = requests.Response()
        response.status_code, response.url = 500, "https://baloncestoenvivo.feb.es/jugador/10/2790964"
        assert fetch_player("10", "2790964", get=lambda url, **_: response) is None
        assert "2790964" not in caplog.text and "500" in caplog.text
