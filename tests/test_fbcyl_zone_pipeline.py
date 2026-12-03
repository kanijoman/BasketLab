"""FBCYL zones across the report pipelines (#150): weekly PNGs, league baseline, team report."""
from unittest.mock import MagicMock

from db_helpers import new_mock_db
from src.services.team_report_service import TeamReportService


def _pt(x, y):
    return {"xnormalize": x, "ynormalize": y}


def _doc():
    mk = lambda tid, uuid, made, miss: {  # noqa: E731
        "teamIdExtern": tid, "name": f"T{tid}",
        "players": [{"uuid": uuid, "name": uuid, "data": {
            "shootingOfTwoSuccessfulPoint": [_pt(11.6, 50.0)] * made,
            "shootingOfTwoFailedPoint": [_pt(11.6, 50.0)] * miss}}]}
    # six teams: with only two, the quartiles of the competition would coincide with its extremes (#760)
    return {"stats": {"teams": [mk(1, "a", 9, 1), mk(2, "b", 2, 8), mk(3, "c", 4, 6), mk(4, "d", 5, 5), mk(5, "e", 6, 4), mk(6, "f", 7, 3)]}}


def _coll():
    c = new_mock_db()["FBCYL_Q"]
    c.insert_one(_doc())
    return c






def test_team_report_loads_fbcyl_zones_rated_against_the_league():
    db = MagicMock()
    db.connection.get_collection.return_value = _coll()
    svc = TeamReportService(db, stats=MagicMock())
    zones = {z["zone"]: z for z in svc._load_zones("FBCYL_1A_2026", "1")}
    assert zones["key_area"]["fga"] == 10 and zones["key_area"]["rating"] == "above"


def test_the_zones_of_the_competition_are_read_once_for_every_team_and_mode_1134(monkeypatch):
    """``_load_zones`` read the shots of the whole competition (the reference of the ratings) once per team AND mode: 2 × teams times the same answer."""
    from src.shotcharts import zone_distribution

    calls = []
    real = zone_distribution.zone_counts_by_owner
    monkeypatch.setattr(zone_distribution, "zone_counts_by_owner", lambda *a, **k: (calls.append(a[1]), real(*a, **k))[1])
    db = MagicMock()
    db.connection.get_collection.return_value = _coll()
    svc = TeamReportService(db, stats=MagicMock())
    shared = [svc._load_zones("FBCYL_1A_2026", str(t)) for t in range(1, 7) for _mode in ("own", "rival")]
    assert calls == ["FBCYL_1A_2026"]
    calls[:] = []
    alone = [TeamReportService(db, stats=MagicMock())._load_zones("FBCYL_1A_2026", str(t)) for t in range(1, 7) for _mode in ("own", "rival")]
    assert shared == alone                                          # the same ratings as a service per team
    shared[0][0]["rating"] = "changed by a caller"
    assert svc._load_zones("FBCYL_1A_2026", "1")[0]["rating"] != "changed by a caller"      # what a caller does to its copy never reaches the next one
