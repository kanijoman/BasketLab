"""The sources, one registry with their capabilities (#1162): ``config/sources.json``, read by Python (``src/utils/sources.py``) and by the web (``lib/sources.ts``).

Talent knew only two leagues because each site deduced it its own way (``feb:`` for any person that was not FBCYL, ``startsWith('fbcyl:')`` in two pages, the live rosters only when the
collection was not FBCYL). The registry says once which sources exist, how their people are named and what each can do; a source that is not in it is never guessed.
"""
import json
import re
from pathlib import Path

import pytest

from src.utils import sources
from src.utils.sources import CAPABILITIES, SOURCES, can, person_id, source_of_collection, source_of_person

ROOT = Path(__file__).resolve().parent.parent


def test_every_source_declares_the_same_capabilities_and_its_own_prefix():
    assert {"feb", "fbcyl"} <= set(SOURCES)
    for name, source in SOURCES.items():
        assert set(source["can"]) == set(CAPABILITIES), name
        assert all(isinstance(v, bool) for v in source["can"].values()), name
    prefixes = [s["person_prefix"] for s in SOURCES.values()]
    assert len(prefixes) == len(set(prefixes)) and all(re.fullmatch(r"[a-z]+", p) for p in prefixes)


@pytest.mark.parametrize("source", sorted(SOURCES))
def test_a_person_id_goes_back_to_its_source_and_key(source):
    pid = person_id(source, "abc-123")
    assert pid == f"{SOURCES[source]['person_prefix']}:abc-123"
    assert source_of_person(pid) == source


@pytest.mark.parametrize("pid", ["", "10100", "nope:1", "FEB:1", "feb", None])
def test_a_person_without_a_known_prefix_has_no_source(pid):
    assert source_of_person(pid) is None


def test_an_unknown_source_is_an_error_never_a_default():
    with pytest.raises(KeyError):
        person_id("nba", "1")
    with pytest.raises(KeyError):
        can("nba", "talent")


def test_the_collection_names_say_their_source():
    assert source_of_collection("FBCYL_SE_2025_A") == "fbcyl"
    assert source_of_collection("FEB_LF2_2025_A") == "feb"


def test_the_live_rosters_are_only_febs_because_a_fbcyl_team_id_is_not_a_feb_one():
    assert can("feb", "live_rosters") and not can("fbcyl", "live_rosters")


def test_talent_publishes_exactly_the_leagues_the_registry_says():
    """The leagues of the contract of ``talent-data`` (what the web types as ``TalentRow.league``) are the sources with ``talent`` true: a source turned on in one place and not the other fails here."""
    contract = (ROOT / "frontend" / "src" / "market" / "contract.generated.ts").read_text(encoding="utf-8")
    declared = set(re.findall(r"'(\w+)'", re.search(r"league: ([^\n]+)", contract).group(1)))
    assert declared == {name for name in SOURCES if can(name, "talent")}


def test_the_file_is_the_one_the_web_reads():
    assert json.loads((ROOT / "config" / "sources.json").read_text(encoding="utf-8"))["sources"] == sources.SOURCES


@pytest.mark.parametrize("links, named", [
    ({}, {"feb": "feb:77", "fbcyl": "fbcyl:77"}),
    ({"feb:77": "feb:12", "fbcyl:77": "feb:12"}, {"feb": "feb:12", "fbcyl": "fbcyl:77"}),
], ids=["the id of the source", "several ids in FEB"])
def test_the_season_rows_and_the_zones_name_a_player_the_same_way(links, named):
    """Review of #1236: ``season_rows._person`` and ``zones.zone_table`` must agree for the two leagues Talent publishes (a source other than them is not named after itself in only one of the tables),
    also on a person of FEB with several ids: the one that stays in both, and a linked player of FBCYL keeps hers (#1407)."""
    from src.market.season_rows import _person
    from src.market.zones import zone_table

    shot = ("T1", "77", 0.0, 0.0, True, "restricted_area")      # OwnedShot: team, player, x, y, made, zone
    row = {"player_id": "77", "player_uuid": "77"}
    for league, person in named.items():
        keys = list(zone_table([shot], league == "fbcyl", links=links)["players"])
        assert [key.split("|")[0] for key in keys] == [person] == [_person(row, league, links)]
