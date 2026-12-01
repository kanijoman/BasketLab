"""The bio of the individual scouting by the rule of the most recent source (#1101, point 4; decisions of 01/12/2026): the height is the HIGHEST any source says (it never decreases: FEB repeats
one height in every season for 78 % of the players linked to FIBA), the date of birth never changes. A FEB player of a team of the scouting gets, besides what his FEB page says, what his FEB
rosters of every season and the linked players of FIBA and ACB say (``person_candidates``: the links are computed in memory from the external archive, as ``run_identity_links`` does).

A real game of FIBA (``tests/fixtures/fiba``) and a FEB roster of the same person (the same name and date of birth, which is how ``link_players`` links them).
"""
import gzip
import json
from pathlib import Path

from src.external.fiba_canonical import to_canonical as fiba_canonical
from src.external.fiba_page import parse_game as parse_fiba
from src.local_data.images_export import team_payload
from src.market.person_bio import person_candidates, scouting_identity

FIXTURES = Path(__file__).parent / "fixtures"


def _fiba_game():
    return fiba_canonical(parse_fiba(gzip.decompress((FIXTURES / "fiba" / "123004.flight.gz").read_bytes()).decode("utf-8")))


def _archive(tmp_path, game, roster):
    """An external archive as the publication downloads it: ``fiba/<competition>.jsonl.gz`` (one game per line) and ``rosters/<season>.json``."""
    (tmp_path / "fiba").mkdir()
    (tmp_path / "fiba" / "FIBA_test_2025_.jsonl.gz").write_bytes(gzip.compress((json.dumps({**game, "_season": "2025"}) + "\n").encode("utf-8"), mtime=0))
    (tmp_path / "rosters").mkdir()
    (tmp_path / "rosters" / "2024.json").write_text(json.dumps({"format": 1, "season": "2024", "teams": [], "rows": roster}), encoding="utf-8")
    return tmp_path


def _player(game):
    return next(p for t in game["BOXSCORE"]["TEAM"] for p in t["PLAYER"] if p.get("birth") and p.get("height") and float(p.get("min") or 0) > 0)


def _roster_row(player, height):
    return {"person_id": "feb:777", "season": "2024", "team_id": "10", "name": player.get("full_name") or player["name"], "formacion": None, "birth": player["birth"],
            "nationality": None, "position": None, "dorsal": 7, "height": height}


def test_a_feb_person_has_the_bio_of_his_rosters_and_of_the_linked_players_of_fiba(tmp_path):
    game = _fiba_game()
    player = _player(game)
    candidates = person_candidates(_archive(tmp_path, game, [_roster_row(player, 170)]))
    assert {c["source"] for c in candidates["feb:777"]} == {"feb", "fiba"}
    assert max(int(c["height"]) for c in candidates["feb:777"]) == max(170, int(player["height"]))


def test_the_height_is_the_highest_and_the_date_of_birth_of_the_page_stays():
    candidates = [{"source": "feb", "season": "2024", "birth": "2006-02-01", "height": 170}, {"source": "fiba", "season": "2025", "birth": "2006-02-01", "height": "196"}]
    assert scouting_identity(("01/02/2006", "185 cm"), candidates) == ("01/02/2006", "196 cm")
    assert scouting_identity((None, None), candidates) == ("01/02/2006", "196 cm")              # what the page does not say comes from the sources
    assert scouting_identity(("01/02/2006", "199 cm"), candidates) == ("01/02/2006", "199 cm")
    assert scouting_identity(("01/02/2006", None), []) == ("01/02/2006", None)


class _Feb:
    """The FEB as the publication asks it (the network boundary): no images, the identity of the player page and no «Trayectoria»; the candidates of the external archive."""

    def __init__(self, bio):
        self.bio = bio

    def get(self, url):
        return None

    def length(self, url):
        return None

    def identity(self, team_id, player_id):
        return "01/02/2006", "185 cm"

    def trajectory(self, team_id, player_id):
        return None

    def candidates(self, player_id):
        return self.bio.get(f"feb:{player_id}", [])

    def linked_photo(self, player_id):
        return None

    def default_logo(self, team_id):
        return None


def test_the_images_of_a_feb_team_take_the_highest_height_of_every_source(tmp_path):
    team = {"name": "EQUIPO", "logo": None, "players": {"777": {"name": "JUGADOR", "no": "7", "photo": None}}}
    bio = {"feb:777": [{"source": "fiba", "season": "2025", "birth": "2006-02-01", "height": "196"}]}
    payload = team_payload("C", "10", team, {}, _Feb(bio), workers=1)
    assert (payload["players"]["777"]["birth_date"], payload["players"]["777"]["height"]) == ("01/02/2006", "196 cm")


def test_the_publication_reads_the_external_archive_only_when_it_has_it(tmp_path):
    import run_web_data

    assert run_web_data._other_sources(None) is None and run_web_data._other_sources(str(tmp_path / "missing")) is None
    game = _fiba_game()
    archive = _archive(tmp_path, game, [_roster_row(_player(game), 170)])
    assert "feb:777" in run_web_data._other_sources(str(archive))


def test_the_workflow_of_web_data_downloads_the_external_archive_and_passes_it_without_failing_for_it():
    root = Path(__file__).resolve().parents[1] / ".github"
    text = (root / "workflows" / "web-data.yml").read_text(encoding="utf-8")
    step = text[text.index("- name: Download the external archive"):text.index("- name: Start from the previous publication")]
    assert "uses: ./.github/actions/clone-archive-ext" in step and 'required: "false"' in step     # a missing external archive only warns: the FEB publication goes out
    assert "basketlab-archive-ext" in (root / "actions" / "clone-archive-ext" / "action.yml").read_text(encoding="utf-8")
    assert "run_web_data.py --out web-out --workers 4 --ext archive-ext" in text
