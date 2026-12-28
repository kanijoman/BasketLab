"""The sweep of the players' pages (#1412): who is asked for, what is kept between runs and what stops it.

The roster of a team only lists who is still in it, so its sweep never sees who left. Here each id of the boxes that is on no roster is asked for ONCE. The page is the one of the player IN a team: 12 of the first 182 that
FEB answered said nothing of him, and with another of his teams 8 of the 12 did, so his teams are tried until one names him. What is not a page (404: an id FEB retired; blank in all his teams) is an answer kept for ever,
so none is believed unless the page of somebody who is on a roster can be read before and after. The network is the only fake.
"""
import json
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import mongomock
import pymongo
import pytest

from src.local_data.images_source import BREAK_AFTER
from src.market.player_sweep import plan_players, squads_of_players, sweep_players
from src.market.roster_store import read_people, read_players, write_season
from tests.test_market_player_page import _Response, page

SQUADS = {"feb:1": [("2026", "10")], "feb:2": [("2026", "11"), ("2024", "20")], "feb:3": [("2024", "20")], "feb:4": [("2025", "30")], "feb:9": [("2026", "10")]}
ROSTER = [{"person_id": "feb:9", "season": "2026", "team_id": "10", "name": "EVA PLANTILLA", "birth": "2000-01-01", "nationality": "ESPAÑA", "formacion": True, "position": None, "dorsal": 9, "height": None}]


def _get(answers=None):
    """FEB: each player has a page with a name of his own, but for the ones in ``answers``, ``{player or "team/player": status or bytes}``."""
    asked = []

    def get(url, **_):
        place = "/".join(url.split("/")[-2:])
        player = place.split("/")[1]
        asked.append(place)
        said = (answers or {}).get(place, (answers or {}).get(player, page(name=f"NÚMERO, {player}")))
        return _Response(status=said) if isinstance(said, int) else _Response(said)
    get.asked = asked
    return get


def _sweep(folder, get, squads=None, **kwargs):
    return sweep_players(folder, squads or SQUADS, ROSTER, get=get, sleep=lambda s: None, delay=0, **kwargs)


NOBODY = page(name="")
MANY = {f"feb:{n}": [("2026", "10")] for n in range(100, 200)}
FEB_ANSWERS = "10/9"            # the page of the player of ROSTER, the one that says whether FEB can be believed


class TestPlan:
    def test_only_who_is_on_no_roster_and_was_never_asked_for_the_newest_season_first(self):
        assert plan_players(SQUADS, known={"feb:9", "feb:2"}) == [("feb:1", [("2026", "10")]), ("feb:4", [("2025", "30")]), ("feb:3", [("2024", "20")])]

    def test_the_budget_cuts_the_oldest_and_none_is_everybody(self):
        assert [pid for pid, _ in plan_players(SQUADS, known={"feb:9"}, budget=2)] == ["feb:1", "feb:2"]
        assert len(plan_players(SQUADS, known=set())) == 5 and plan_players({}, known=set()) == []

    def test_a_team_where_he_was_blank_is_not_asked_again_and_a_new_one_is(self):
        blank = {("feb:2", "11"), ("feb:2", "20"), ("feb:3", "20")}
        assert plan_players(SQUADS, known={"feb:1", "feb:4", "feb:9"}, blank=blank) == []
        assert plan_players({"feb:2": [("2027", "40"), *SQUADS["feb:2"]]}, known=set(), blank=blank) == [("feb:2", [("2027", "40")])]


class TestSweep:
    def test_the_rows_are_those_of_a_roster_and_a_retired_id_is_an_answer(self, tmp_path):
        summary = _sweep(tmp_path, _get({"3": 404}))
        rows, gone, blank = read_players(tmp_path)
        assert [(r["person_id"], r["season"], r["team_id"], r["name"]) for r in rows] == [("feb:4", "2025", "30", "4 NÚMERO"), ("feb:1", "2026", "10", "1 NÚMERO"), ("feb:2", "2026", "11", "2 NÚMERO")]
        assert (gone, blank) == ({"feb:3"}, set())
        assert summary == {"planned": 4, "read": 3, "gone": 1, "blank": 0, "missing": [], "left": 0, "stopped": False, "changed": ["2026", "2025", "2024"]}

    def test_the_second_run_asks_for_nobody_and_changes_no_byte(self, tmp_path):
        _sweep(tmp_path, _get({"3": 404, "1": NOBODY}))
        before = {p.name: p.read_bytes() for p in tmp_path.glob("*.json")}
        again = _get()
        assert _sweep(tmp_path, again)["planned"] == 0 and again.asked == []
        assert {p.name: p.read_bytes() for p in tmp_path.glob("*.json")} == before

    def test_who_did_not_answer_is_asked_for_again_and_the_others_are_not(self, tmp_path):
        summary = _sweep(tmp_path, _get({"2": 500}))
        assert summary["missing"] == ["feb:2"] and not summary["stopped"]
        again = _get()
        assert _sweep(tmp_path, again)["read"] == 1 and again.asked == [FEB_ANSWERS, "11/2"]
        assert {r["person_id"] for r in read_players(tmp_path)[0]} == {"feb:1", "feb:2", "feb:3", "feb:4"}

    def test_the_budget_stops_the_first_load_and_the_next_run_goes_on_where_it_was(self, tmp_path):
        assert _sweep(tmp_path, _get(), budget=3)["left"] == 1
        again = _get()
        assert _sweep(tmp_path, again, budget=3)["left"] == 0 and again.asked == [FEB_ANSWERS, "20/3"]

    def test_it_waits_between_requests(self, tmp_path):
        slept = []
        sweep_players(tmp_path, {"feb:1": [("2026", "10")], "feb:2": [("2026", "11")]}, ROSTER, get=_get(), sleep=slept.append, delay=1.5)
        assert slept == [1.5, 1.5]

    def test_nobody_to_ask_for_asks_nothing(self, tmp_path):
        get = _get()
        assert _sweep(tmp_path, get, squads={"feb:9": [("2026", "10")]})["planned"] == 0 and get.asked == []


class TestThePageOfAnotherTeam:
    def test_a_page_with_nothing_of_him_asks_with_his_next_team_and_the_row_is_of_the_one_that_names_him(self, tmp_path):
        """The season and the team of the row are a squad he was in: the union of the ids reads them together (``identity_link_feb``)."""
        get = _get({"11/2": NOBODY})
        assert _sweep(tmp_path, get, squads={"feb:2": SQUADS["feb:2"]})["read"] == 1
        [row], _, blank = read_players(tmp_path)
        assert (row["season"], row["team_id"], row["name"]) == ("2024", "20", "2 NÚMERO") and not blank and get.asked == [FEB_ANSWERS, "11/2", "20/2"]

    def test_blank_in_all_his_teams_is_an_answer_until_he_plays_in_another_one(self, tmp_path):
        """Four of the twelve: with nobody left to ask for, ten of them in a row would stop the sweep, red, every day."""
        summary = _sweep(tmp_path, _get({"2": NOBODY}), squads={"feb:2": SQUADS["feb:2"]})
        assert (summary["blank"], summary["missing"], summary["stopped"]) == (1, [], False) and read_players(tmp_path) == ([], set(), {("feb:2", "11"), ("feb:2", "20")})
        later = _get()
        assert _sweep(tmp_path, later, squads={"feb:2": [("2027", "40"), *SQUADS["feb:2"]]})["read"] == 1 and later.asked == [FEB_ANSWERS, "40/2"]

    def test_the_team_where_he_was_blank_is_not_asked_again_when_the_next_one_did_not_answer_regression(self, tmp_path):
        """Review of #1425: he is still to be asked for, and only with the team that is left."""
        squads = {"feb:2": SQUADS["feb:2"]}
        summary = _sweep(tmp_path, _get({"11/2": NOBODY, "20/2": 500}), squads=squads)
        assert (summary["missing"], summary["blank"]) == (["feb:2"], 0) and read_players(tmp_path) == ([], set(), {("feb:2", "11")})
        again = _get()
        assert _sweep(tmp_path, again, squads=squads)["read"] == 1 and again.asked == [FEB_ANSWERS, "20/2"]

    @pytest.mark.parametrize("second, answer", [(500, "missing"), (404, "gone")])
    def test_what_his_next_team_says_is_the_answer(self, tmp_path, second, answer):
        summary = _sweep(tmp_path, _get({"11/2": NOBODY, "20/2": second}), squads={"feb:2": SQUADS["feb:2"]})
        assert bool(summary["missing"]) == (answer == "missing") and summary["gone"] == (answer == "gone") and summary["blank"] == 0


class TestWhenFebDoesNotAnswer:
    @pytest.mark.parametrize("down", [404, 500, NOBODY])
    def test_nothing_is_believed_when_the_page_of_somebody_on_a_roster_cannot_be_read(self, tmp_path, down):
        """A retired id is kept for ever: if FEB moved its pages, or answered 404 to everything one morning, the whole backlog would be retired in silence."""
        get = _get({str(n): down for n in range(1, 10)})
        summary = _sweep(tmp_path, get)
        assert summary["read"] == summary["gone"] == summary["blank"] == 0 and summary["stopped"] and len(summary["missing"]) == 4 and not list(tmp_path.glob("*.json")) and get.asked == [FEB_ANSWERS]

    @pytest.mark.parametrize("down", [404, NOBODY])
    def test_it_is_asked_again_at_the_end_so_a_404_of_half_way_is_not_kept_for_ever(self, tmp_path, down):
        """FEB stops having pages in the middle of the run: the names read before are good, and the retired ids of the run may not be."""
        answers = {"10/102": 404, **{f"10/{n}": down for n in range(110, 200)}}
        get = _get(answers)

        def down_half_way(url, **kwargs):
            if len(get.asked) > 5:
                answers["9"] = down
            return get(url, **kwargs)
        summary = _sweep(tmp_path, down_half_way, squads=MANY)
        assert (summary["read"], summary["gone"], summary["blank"], summary["stopped"]) == (9, 0, 0, True) and len(summary["missing"]) == 91
        rows, gone, blank = read_players(tmp_path)
        assert len(rows) == 9 and not gone and not blank

    def test_feb_going_down_half_way_stops_the_run_and_what_was_read_is_saved(self, tmp_path):
        get = _get({"102": 404, **{str(n): 500 for n in range(105, 200)}})
        summary = _sweep(tmp_path, get, squads=MANY)
        assert (summary["read"], summary["gone"], summary["stopped"], len(summary["missing"])) == (4, 1, True, 95) and len(get.asked) == 1 + 5 + BREAK_AFTER + 1
        assert len(read_players(tmp_path)[0]) == 4 and read_players(tmp_path)[1] == {"feb:102"}

    def test_a_few_failures_apart_do_not_stop_it(self, tmp_path):
        squads = {pid: MANY[pid] for pid in list(MANY)[:40]}
        summary = _sweep(tmp_path, _get({str(n): 500 for n in range(100, 140, 2)}), squads=squads)
        assert summary["read"] == 20 and not summary["stopped"]


class TestReadPeople:
    """What the links and the publication read: the rosters and, for who is on none, his page."""

    def test_a_player_on_a_roster_is_what_the_roster_says_and_the_others_what_their_page_does(self, tmp_path):
        write_season(tmp_path / "rosters", "2026", ROSTER)
        _sweep(tmp_path / "players", _get({"3": 404}))
        people = read_people(tmp_path)
        assert [r["person_id"] for r in people] == ["feb:9", "feb:4", "feb:1", "feb:2"] and people[0] == ROSTER[0]
        late = {**ROSTER[0], "person_id": "feb:1", "name": "ANA TARDE"}                          # the page was read before a roster listed the player
        write_season(tmp_path / "rosters", "2026", [*ROSTER, late])
        assert [r["name"] for r in read_people(tmp_path) if r["person_id"] == "feb:1"] == ["ANA TARDE"]

    def test_no_pages_yet_is_the_rosters_and_no_archive_is_nobody(self, tmp_path):
        write_season(tmp_path / "rosters", "2026", ROSTER)
        assert read_people(tmp_path) == ROSTER and read_people(tmp_path / "nowhere") == []

    def test_a_file_that_cannot_be_read_stops_the_publication(self, tmp_path):
        (tmp_path / "players").mkdir()
        (tmp_path / "players" / "2026.json").write_text(json.dumps({"format": 99, "season": "2026", "rows": [], "gone": [], "blank": []}), encoding="utf-8")
        with pytest.raises(ValueError, match="2026.json"):
            read_people(tmp_path)


@pytest.fixture()
def connection(monkeypatch):
    """Two seasons of FEB and one collection of FBCYL, which has no pages."""
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))
    import fbcyl_games
    import games

    monkeypatch.setattr(pymongo, "MongoClient", mongomock.MongoClient)
    from src.database import shared_handler as _shared

    _shared.shared_handler.cache_clear()
    handler = _shared.shared_handler()
    db = handler.connection.client["BASKETBALL"]
    for name, season in (("LF_ENDESA_2025_2026_Liga_Regular_Único", "2025"), ("LF_ENDESA_2024_2025_Liga_Regular_Único", "2024")):
        docs = games.build_games()
        db[name].insert_many(docs if season == "2024" else docs[:1])
        db["COLLECTION_META"].insert_one({"_id": name, "league": "FEB", "competition_label": "LF ENDESA", "season_value": season, "season_label": f"{season}/{int(season) + 1}", "group_label": "x"})
    db["FBCYL_1ª_FASE-GRUPO_A-1_2026_"].insert_many(fbcyl_games.build_games())
    yield handler.connection
    _shared.shared_handler.cache_clear()


class TestSquadsOfPlayers:
    """Who has played, and in which teams, from the games of the archive: the same season key the rosters and the rows of Talent use."""

    def test_each_player_of_feb_has_every_team_of_his_with_its_season_the_newest_first(self, connection):
        names = ["LF_ENDESA_2025_2026_Liga_Regular_Único", "LF_ENDESA_2024_2025_Liga_Regular_Único", "FBCYL_1ª_FASE-GRUPO_A-1_2026_"]
        found = squads_of_players(connection, names, [])
        db = connection.client["BASKETBALL"]
        played = {(f"feb:{p['id']}", season, str(t["id"])) for name, season in ((names[0], "2025"), (names[1], "2024")) for g in db[name].find() for t in g["BOXSCORE"]["TEAM"] for p in t["PLAYER"]}
        assert {(pid, *squad) for pid, squads in found.items() for squad in squads} == played and {season for _, season, _ in played} == {"2024", "2025"}
        assert all(squads == sorted(squads, reverse=True) for squads in found.values()) and any(len(squads) > 1 for squads in found.values())

    def test_a_collection_with_no_games_adds_nobody(self, connection):
        connection.client["BASKETBALL"]["EMPTY_FEB_2025_2026_Liga_Regular_A"].insert_one({"_id": 1, "HEADER": {}})
        assert squads_of_players(connection, ["EMPTY_FEB_2025_2026_Liga_Regular_A"], []) == {}


class TestEntryPoint:
    """``python run_player_sweep.py --ext DIR``: the ids come from the games, who is on a roster from ``DIR/rosters`` and the pages go to ``DIR/players``."""

    @pytest.fixture()
    def run(self, connection, monkeypatch, tmp_path):
        import run_player_sweep
        from src.market import player_sweep

        write_season(tmp_path / "rosters", "2026", ROSTER)
        monkeypatch.setattr(player_sweep, "sweep_players", partial(sweep_players, sleep=lambda s: None))

        def main(get, *more):
            monkeypatch.setattr("requests.get", get)
            return run_player_sweep.main(["--ext", str(tmp_path), *more])
        return main

    def test_everybody_in_the_games_gets_his_page_over_the_runs_the_budget_needs(self, run, connection, tmp_path, capsys):
        db = connection.client["BASKETBALL"]
        played = {f"feb:{p['id']}" for name in ("LF_ENDESA_2025_2026_Liga_Regular_Único", "LF_ENDESA_2024_2025_Liga_Regular_Único") for g in db[name].find() for t in g["BOXSCORE"]["TEAM"] for p in t["PLAYER"]}
        assert run(_get(), "--budget", "5") == 0 and len(read_players(tmp_path / "players").rows) == 5
        assert f"{len(played) - 5} left for the next run" in capsys.readouterr().out
        assert run(_get()) == 0 and {r["person_id"] for r in read_players(tmp_path / "players").rows} == played
        again = _get()
        assert run(again) == 0 and again.asked == []

    def test_feb_down_is_a_red_run_that_writes_nothing_and_a_few_pages_missing_are_not(self, run, tmp_path, capsys):
        assert run(lambda url, **_: _Response(status=500)) == 1 and not (tmp_path / "players").exists()
        get = _get()
        missing = []

        def one_missing(url, **kwargs):
            answer = get(url, **kwargs)
            if len(get.asked) == 3:
                missing.append(get.asked[-1])
                return _Response(status=500)
            return answer
        assert run(one_missing) == 0 and len(missing) == 1
        assert missing[0].split("/")[1] not in capsys.readouterr().out, "the log of the workflow is public: no id of a player"
        only_that_one = _get({missing[0]: 500})
        assert run(only_that_one) == 0 and only_that_one.asked == [FEB_ANSWERS, missing[0]]                 # with nobody else left it is not red every day either

    def test_no_connection_is_its_own_code(self, monkeypatch, tmp_path):
        import run_player_sweep

        monkeypatch.setattr("src.database.shared_handler.shared_handler", lambda: SimpleNamespace(is_connected=lambda: False))
        assert run_player_sweep.main(["--ext", str(tmp_path)]) == 2
