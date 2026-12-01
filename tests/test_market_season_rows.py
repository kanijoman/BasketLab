"""The Talent row (B2, #878): the games of a player summed per competition, season AND team. A transfer inside a competition is two rows (the team is part of the statistics: the context
changes), the phases and groups of one competition are one row, and the minutes are seconds for FEB and FBCYL alike (FBCYL's ``timePlayed`` is whole minutes: measured on the archive,
a team adds up to 200 there and to 12,000 in FEB for 5 x 40 minutes)."""
import random
import sys
from collections import defaultdict
from pathlib import Path

import pytest
from db_helpers import new_mock_db

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_vectors import fbcyl_games  # noqa: E402
from local_vectors.games import build_games  # noqa: E402
from src.local_data.export import export_collection  # noqa: E402
from src.market.season_rows import attach_bio, season_player_rows  # noqa: E402

COUNTS = ("pts", "p1m", "p1a", "p2m", "p2a", "p3m", "p3a", "assist", "ro", "rd", "rt", "st", "to", "bs", "pf", "rf", "val", "pllss")


def _payload(name, games):
    collection = new_mock_db(name)[name]
    collection.insert_many(games)
    return export_collection(collection, name)


@pytest.fixture(scope="module")
def feb():
    return _payload("LEAGUE", build_games())


@pytest.fixture(scope="module")
def fbcyl():
    return _payload("FBCYL_X_2026_", fbcyl_games.build_games())


def test_one_row_per_player_and_team_with_the_games_summed(feb):
    rows = season_player_rows([("Liga Regular", feb)])
    expected = defaultdict(lambda: defaultdict(int))
    for r in feb["player_rows"]:
        e = expected[(f"feb:{r['player_id']}", str(r["team_id"]))]
        e["games"] += 1
        for field in ("minutes", *COUNTS):
            e[field] += r[field]
    assert {(r["person_id"], r["team_id"]) for r in rows} == set(expected)
    for r in rows:
        want = expected[(r["person_id"], r["team_id"])]
        assert r["games"] == want["games"] and r["minutes"] == want["minutes"]          # FEB minutes are seconds already
        assert all(r[f] == want[f] for f in COUNTS)


def test_fbcyl_minutes_become_seconds_and_the_person_is_the_uuid(fbcyl):
    rows = season_player_rows([("1ª FASE-GRUPO A-1", fbcyl)])
    raw = defaultdict(int)
    for r in fbcyl["player_rows"]:
        raw[(f"fbcyl:{r['player_uuid']}", str(r["team_id"]))] += r["minutes"]
    assert {(r["person_id"], r["team_id"]): r["minutes"] for r in rows} == {k: v * 60 for k, v in raw.items()}
    assert all(r["league"] == "fbcyl" and isinstance(r["team_id"], str) for r in rows)


@pytest.mark.parametrize("payload_name", ["feb", "fbcyl"])
def test_a_team_plays_about_five_times_forty_minutes_a_game_in_both_formats(payload_name, request):
    """The unit check of the measured archive: a team is on court 5 x 2400 s = 12,000 s a game. The fixtures vary (players without minutes, overtime), so the band is wide, but a
    unit that was wrong would be 60 times off in either direction (200 s or 720,000 s)."""
    payload = request.getfixturevalue(payload_name)
    by_team, games = defaultdict(int), defaultdict(set)
    for row in season_player_rows([("g", payload)]):
        by_team[row["team_id"]] += row["minutes"]
    for pr in payload["player_rows"]:
        games[str(pr["team_id"])].add(pr["match_id"])
    assert by_team and all(8000 <= total / len(games[team]) <= 14000 for team, total in by_team.items())


def test_a_player_in_two_groups_of_the_competition_is_one_row_with_both_groups(feb):
    half = len(feb["player_rows"]) // 2
    first = {**feb, "player_rows": feb["player_rows"][:half]}
    second = {**feb, "player_rows": feb["player_rows"][half:]}
    together = season_player_rows([("Liga Regular · A", first), ("Play-offs", second)])
    whole = season_player_rows([("Liga Regular", feb)])
    assert [(r["person_id"], r["team_id"], r["games"], r["minutes"], r["pts"]) for r in together] == [(r["person_id"], r["team_id"], r["games"], r["minutes"], r["pts"]) for r in whole]
    assert any(r["groups"] == ["Liga Regular · A", "Play-offs"] for r in together) or any(len(r["groups"]) == 2 for r in together)
    assert all(set(r["groups"]) <= {"Liga Regular · A", "Play-offs"} for r in together)


def test_a_transfer_inside_a_competition_is_two_rows():
    row = {"is_local": True, "won": True, "player_name": "J. MOVER", "minutes": 1200, "pts": 10, "match_id": 1, "starttime": "03-10-2025 - 12:30",
           **{f: 0 for f in COUNTS if f != "pts"}}
    payload = {"league": "feb", "collection": "X", "player_rows": [
        {**row, "player_id": "77", "team_id": "101", "team_name": "ALPHA"},
        {**row, "player_id": "77", "team_id": "102", "team_name": "BRAVO", "match_id": 2},
        {**row, "player_id": "77", "team_id": "102", "team_name": "BRAVO", "match_id": 3}], "team_rows": []}
    rows = season_player_rows([("g", payload)])
    assert [(r["person_id"], r["team_id"], r["team_name"], r["games"], r["pts"]) for r in rows] == [("feb:77", "101", "ALPHA", 1, 10), ("feb:77", "102", "BRAVO", 2, 20)]


def test_missing_values_count_as_zero_and_a_row_without_minutes_is_not_a_game():
    base = {"player_id": "5", "team_id": "9", "team_name": "T", "player_name": "A. B C", "match_id": 1, "is_local": True, "won": False, "starttime": "x"}
    payload = {"league": "feb", "collection": "X", "team_rows": [], "player_rows": [
        {**base, "minutes": 600, "pts": None, "p3m": 2, "p3a": None},
        {**base, "match_id": 2, "minutes": 0, "pts": 99}]}
    (row,) = season_player_rows([("g", payload)])
    assert (row["games"], row["minutes"], row["pts"], row["p3m"], row["p3a"], row["assist"]) == (1, 600, 0, 2, 0, 0)


def test_the_name_is_the_most_used_one_and_the_order_of_the_rows_does_not_matter(feb):
    renamed = [dict(r) for r in feb["player_rows"]]
    target = next(r for r in renamed)
    for r in renamed:
        if (r["player_id"], r["team_id"]) == (target["player_id"], target["team_id"]):
            r["player_name"] = "Z. LATE SPELLING"
    first = season_player_rows([("g", {**feb, "player_rows": renamed})])
    shuffled = renamed[:]
    random.Random(3).shuffle(shuffled)
    second = season_player_rows([("g", {**feb, "player_rows": shuffled})])
    assert first == second == sorted(first, key=lambda r: (r["person_id"], r["team_id"]))
    assert next(r for r in first if r["person_id"] == f"feb:{target['player_id']}" and r["team_id"] == target["team_id"])["name"] == "Z. LATE SPELLING"


def test_the_name_is_the_one_of_the_last_game_as_in_analytics_not_the_most_used_one(feb):
    """#1163 (decision of 01/12/2026): the name shown is the one of the player's last game, as Analytics shows it (#652), not the most used one: a corrected spelling counts from its first game."""
    from datetime import datetime

    renamed = [dict(r) for r in feb["player_rows"]]
    target = renamed[0]
    mine = [r for r in renamed if (r["player_id"], r["team_id"]) == (target["player_id"], target["team_id"])]
    assert len(mine) >= 2
    last = max(mine, key=lambda r: datetime.strptime(r["starttime"], "%d-%m-%Y - %H:%M"))
    last["player_name"] = "Z. LATE SPELLING"                                                  # one game of several: never the most used
    rows = season_player_rows([("g", {**feb, "player_rows": renamed})])
    assert next(r for r in rows if r["person_id"] == f"feb:{target['player_id']}" and r["team_id"] == target["team_id"])["name"] == "Z. LATE SPELLING"


def test_no_payloads_no_rows_and_the_same_run_twice_is_identical(feb):
    assert season_player_rows([]) == [] and season_player_rows([("g", {"league": "feb", "collection": "X", "player_rows": [], "team_rows": []})]) == []
    assert season_player_rows([("g", feb)]) == season_player_rows([("g", feb)])


def _row(person, team, league="feb"):
    return {"person_id": person, "team_id": team, "league": league, "name": "A. B C"}


def _roster(person, team, season="2025", **over):
    return {"person_id": person, "season": season, "team_id": team, "name": "ANA BEATRIZ CASTRO", "birth": "2004-05-06", "height": 178, "position": "Base",
            "nationality": "ESPAÑA", "formacion": True, "dorsal": 7, **over}


class TestBio:
    """The date of birth, height and position come from the roster of FEB (A2): the key is the person, the season and the team."""

    def test_the_roster_of_the_same_season_and_team_gives_the_bio(self):
        (row,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10")], "2025")
        assert (row["birth"], row["height"], row["position"], row["nationality"], row["formacion"], row["full_name"]) == ("2004-05-06", 178, "Base", "ESPAÑA", True, "ANA BEATRIZ CASTRO")

    def test_the_roster_of_another_season_fills_what_the_season_does_not_say(self):
        (row,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10", season="2024", height=170)], "2025")
        assert (row["birth"], row["height"], row["full_name"], row["nationality"]) == ("2004-05-06", 170, "ANA BEATRIZ CASTRO", "ESPAÑA")
        assert row["bio_from"]["height"] == "2024:10"

    def test_formation_and_shirt_belong_to_the_roster_of_that_season_and_never_come_from_another_one(self):
        (row,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10", season="2024")], "2025")
        assert row["dorsal"] is None and row["formacion"] is None and "dorsal" not in row["bio_from"] and "formacion" not in row["bio_from"]

    def test_a_field_the_own_roster_leaves_empty_is_filled_field_by_field_not_by_whole_roster(self):
        """Bug of the first sweep (height 13 % and position 10 %): FEB leaves them as ``-`` and the row took the whole roster of the team, empty fields included."""
        roster = [_roster("feb:1", "10", height=None, position=None), _roster("feb:1", "11", height=181, position="Escolta"), _roster("feb:1", "10", season="2024", height=170, position="Alero")]
        (row,) = attach_bio([_row("feb:1", "10")], roster, "2025")
        assert (row["height"], row["position"], row["birth"], row["dorsal"]) == (181, "Escolta", "2004-05-06", 7)
        assert row["bio_from"] == {"height": "2025:11", "position": "2025:11"}

    def test_the_most_recent_season_wins_whatever_the_season_of_the_row(self):
        """Decision of 01/12/2026: the latest value is the one that counts (it used to be the season nearest the row: 2024 here, 175)."""
        roster = [_roster("feb:1", "10", season=y, height=h, position=None) for y, h in (("2021", 170), ("2024", 175), ("2027", 190))]
        (row,) = attach_bio([_row("feb:1", "10")], roster, "2025")
        assert row["height"] == 190
        (tie,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10", season="2024", height=170, position=None), _roster("feb:1", "10", season="2026", height=180, position=None)], "2025")
        assert tie["height"] == 180

    def test_the_own_roster_when_it_is_the_most_recent_leaves_no_trace(self):
        (row,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10"), _roster("feb:1", "10", season="2024", height=170)], "2025")
        assert row["height"] == 178 and row["bio_from"] == {}

    def test_height_and_position_come_out_normalised(self):
        (row,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10", height="6-7", position="A-Pívot")], "2025")
        assert (row["height"], row["position"], row["position_group"]) == (201, "Ala-Pívot", "F")

    def test_nobody_says_it_means_none_and_an_unreadable_value_does_not_hide_a_good_one(self):
        (row,) = attach_bio([_row("feb:1", "10")], [_roster("feb:1", "10", height="-", position="xyz"), _roster("feb:1", "10", season="2024", height=170, position=None)], "2025")
        assert (row["height"], row["position"], row["position_group"]) == (170, None, None)

    def test_a_team_without_roster_takes_the_person_data_of_the_other_team_and_a_team_with_one_keeps_its_own(self):
        rows = attach_bio([_row("feb:1", "10"), _row("feb:1", "11")], [_roster("feb:1", "10", position="Escolta")], "2025")
        assert [(r["team_id"], r["birth"], r["position"]) for r in rows] == [("10", "2004-05-06", "Escolta"), ("11", "2004-05-06", "Escolta")]
        own = attach_bio([_row("feb:1", "11")], [_roster("feb:1", "10", position="Escolta"), _roster("feb:1", "11", position="Alero")], "2025")
        assert own[0]["position"] == "Alero"

    def test_fbcyl_and_players_without_roster_keep_their_row_with_nothing_known(self):
        rows = attach_bio([_row("fbcyl:u1", "7", "fbcyl"), _row("feb:2", "10")], [_roster("feb:1", "10")], "2025")
        assert [r["person_id"] for r in rows] == ["fbcyl:u1", "feb:2"]
        assert all(r[f] is None for r in rows for f in ("birth", "height", "position", "position_group", "nationality", "formacion", "dorsal", "full_name")) and all(r["bio_from"] == {} for r in rows)

    def test_the_inputs_are_not_changed_and_the_result_is_the_same_in_any_order(self):
        base, roster = [_row("feb:1", "10"), _row("feb:2", "10")], [_roster("feb:1", "10"), _roster("feb:2", "10", birth="2005-01-01")]
        before = [dict(r) for r in base]
        first = attach_bio(base, roster, "2025")
        assert base == before and first == attach_bio(list(reversed(base)), list(reversed(roster)), "2025")[::-1]


def _linked_row(person, team="t1"):
    return {"person_id": person, "name": "X", "team_id": team, "team_name": "Club", "league": "fbcyl", "groups": ["G"], "games": 1, "minutes": 60}


def test_two_fbcyl_uuids_linked_to_the_same_feb_person_are_not_merged_regression():
    """#1129: both were given ``linked_to`` the same FEB id and Talent fused them silently; they cannot both be her (same season and category)."""
    rows = [_linked_row("fbcyl:u1"), _linked_row("fbcyl:u2", team="t2"), _linked_row("fbcyl:u3")]
    roster = [{"person_id": "feb:9", "name": "A B", "birth": "2010-01-01", "season": "2026", "team_id": "1"}]

    out = {r["person_id"]: r for r in attach_bio(rows, roster, "2026", linked={"fbcyl:u1": "feb:9", "fbcyl:u2": "feb:9", "fbcyl:u3": "feb:10"})}

    assert out["fbcyl:u1"]["linked_to"] is None and out["fbcyl:u2"]["linked_to"] is None
    assert out["fbcyl:u1"]["link_conflict"] == ["fbcyl:u2"] and out["fbcyl:u2"]["link_conflict"] == ["fbcyl:u1"]
    assert out["fbcyl:u3"]["linked_to"] == "feb:10" and out["fbcyl:u3"]["link_conflict"] == []


def test_one_person_in_two_teams_keeps_her_link():
    """A transfer is two rows of the SAME person_id: not a conflict."""
    rows = [_linked_row("fbcyl:u1"), _linked_row("fbcyl:u1", team="t2")]

    out = attach_bio(rows, [], "2026", linked={"fbcyl:u1": "feb:9"})

    assert [r["linked_to"] for r in out] == ["feb:9", "feb:9"] and all(r["link_conflict"] == [] for r in out)


# Issue #1182: a game in which NOBODY of a team has minutes is not a game of those players (the box did not record them: about half of the youth games of FBCYL), but it must not vanish without a mark:
# the row says how many there were. A player who simply did not play (0 minutes while his team has them) is not that: he has no game and no mark. Real FBCYL games from which the minutes are taken out
# as the box leaves them. The rows of the Talent publication keep the players without minutes (``played_only=False``); the web tables do not (they never counted them).
def _gap_payload(name, whole_team=None, one_player=None):
    games = fbcyl_games.build_games()
    removed = set()
    if whole_team:
        game, team = whole_team
        for player in games[game]["stats"]["teams"][team]["players"]:
            if player.get("timePlayed"):
                removed.add(str(player["uuid"]))
                player["timePlayed"] = 0
    if one_player:
        game, team = one_player
        player = next(p for p in games[game]["stats"]["teams"][team]["players"] if p.get("timePlayed"))
        removed.add(str(player["uuid"]))
        player["timePlayed"] = 0
    collection = new_mock_db(name)[name]
    collection.insert_many(games)
    team_id = str(games[(whole_team or one_player)[0]]["stats"]["teams"][(whole_team or one_player)[1]]["teamIdExtern"])
    return export_collection(collection, name, played_only=False), removed, team_id


def _by_key(rows):
    return {(r["person_id"], r["team_id"]): r for r in rows}


def test_a_game_without_minutes_is_counted_apart_not_lost_silently_regression():
    whole = _by_key(season_player_rows([("A", _payload("FBCYL_FULL_2026_", fbcyl_games.build_games()))]))
    payload, removed, team = _gap_payload("FBCYL_GAP_2026_", whole_team=(0, 0))
    got = _by_key(season_player_rows([("A", payload)]))

    affected = {k for k in got if k[0].removeprefix("fbcyl:") in removed and k[1] == team}
    assert affected
    for key in affected:
        assert got[key]["games_without_minutes"] == 1
        assert got[key]["games"] == whole[key]["games"] - 1                        # the game does not count for the player, and the row says it
    assert all(r["games_without_minutes"] == 0 for k, r in got.items() if k not in affected)


def test_a_player_who_did_not_play_is_not_a_game_without_minutes():
    payload, removed, team = _gap_payload("FBCYL_DNP_2026_", one_player=(0, 0))
    got = _by_key(season_player_rows([("A", payload)]))

    assert all(r["games_without_minutes"] == 0 for r in got.values())


def test_the_web_rows_still_leave_out_the_players_without_minutes():
    games = fbcyl_games.build_games()
    for player in games[0]["stats"]["teams"][0]["players"]:
        player["timePlayed"] = 0
    collection = new_mock_db("FBCYL_WEB_2026_")["FBCYL_WEB_2026_"]
    collection.insert_many(games)

    web = export_collection(collection, "FBCYL_WEB_2026_")["player_rows"]
    talent = export_collection(collection, "FBCYL_WEB_2026_", played_only=False)["player_rows"]

    assert all(r["minutes"] > 0 for r in web) and any(r["minutes"] == 0 for r in talent) and len(talent) > len(web)


def test_every_row_says_how_many_games_were_left_out_even_with_none(feb):
    rows = season_player_rows([("Liga Regular", feb)])
    assert rows and all(r["games_without_minutes"] == 0 for r in rows)
