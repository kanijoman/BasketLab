"""The live flow of FBCYL against the document of after the match (#1176), over a trimmed REAL recording (28/11/2026, match 7298-39704-40285).

The fixture ``fbcyl_recording_flow`` keeps real moves: a reading of 8 moves, one of 20 plus two moves that the final document does not have, and a stale reading that goes back to 8; the final document has the 20.
Not every move of the flow carries ``eventUuid`` (a quarter of them do not in the real recordings), so the identity of a move is its content: period, clock, kind, team and actor.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.live_prep.fbcyl_recording_report import cadence, compare_flow_with_final, report  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "fbcyl_recording_flow"


def test_the_flow_is_compared_with_the_final_document_by_the_content_of_the_moves():
    result = compare_flow_with_final(FIXTURE)
    assert result["final"] == 20
    assert result["only_final"] == 0                         # nothing the final document has was missed by the flow
    assert result["only_flow"] == 2                          # two moves of the flow that the final document does not keep (a correction of the table)
    assert result["stale"] == 1                              # a reading that goes back is counted, and not used


def test_the_cadence_of_the_content_changes_ignores_the_readings_that_repeat_the_body():
    result = cadence(FIXTURE)
    assert result["changes"] == 3 and result["median_s"] == 120 and result["p90_s"] == 120


def test_a_recording_without_bodies_says_so_instead_of_failing(tmp_path):
    (tmp_path / "polls.jsonl").write_text("", encoding="utf-8")
    assert compare_flow_with_final(tmp_path) is None
    assert cadence(tmp_path) is None


def test_the_report_tells_the_difference_and_the_cadence():
    text = report(FIXTURE)
    assert "2 movimientos del flujo que el documento final no tiene" in text
    assert "mediana 120 s" in text
