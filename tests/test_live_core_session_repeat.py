"""A poll that brings the same document as the one before changes nothing, and the session says so without computing it again (#1179).

Two of every three polls of a real match bring the document of the poll before (476 of 709 in Zamora - Leon, 515 of 869 in 2536133: FEB answers every 10 s and the play-by-play moves less often).
The session answers them with the output it already has and no new alert, and does not parse, update the engine, evaluate the rules or serialise again; the recording still gets the poll
(each poll is a frame with its time). The guard: over the real recordings, the output of every poll equals the one computed from scratch.
"""
import gzip
import json
from pathlib import Path

import pytest

from src.live_core import session as session_module
from src.live_core.engine import LiveEngine
from src.live_core.recorded_feed import RecordedFeed
from src.live_core.session import LiveSession, begin_recording_json, recording_json, set_mode_json, start_json, update_json, update_streaming_json

RECORDINGS = Path(__file__).parent / "recordings"
FIXTURES = Path(__file__).parent / "fixtures"


def _polls(code):
    """The documents a client polling every 10 s gets from the real recording ``code`` (None while it answers nothing)."""
    feed = RecordedFeed.loads((RECORDINGS / f"{code}.rec.json.gz").read_bytes())
    t, out = 0.0, []
    while t <= feed.duration + 10:
        out.append(None if feed.document_at(t) is None or feed.in_any_gap(t) else feed.document_at(t))
        t += 10
    return out


@pytest.fixture
def engine_calls(monkeypatch):
    calls = []
    real = LiveEngine.update
    # the empty match that ``meta["preview_win_prob"]`` plays when the session starts (#1298) is not a poll
    monkeypatch.setattr(LiveEngine, "update", lambda self, doc: (calls.append(1) if (doc.get("PLAYBYPLAY") or {}).get("LINES") else None) or real(self, doc))
    return calls


def test_over_a_real_match_every_poll_gives_what_a_computation_from_scratch_gives():
    code = "2536133"                                             # Cultural - Melilla: 869 polls, 515 of them repeat the one before
    package = (RECORDINGS / f"{code}.package.json").read_text(encoding="utf-8")
    reference = LiveSession(package)
    start_json(package)
    repeated = 0
    previous = None
    for doc in _polls(code):
        if doc is None:
            continue
        text = json.dumps(doc)
        expected = reference.update(json.loads(text))           # the session as it was: every poll computed
        got = json.loads(update_json(text))
        repeated += text == previous
        previous = text
        assert got == json.loads(json.dumps(expected, sort_keys=True, ensure_ascii=False))
    assert repeated > 500                                        # the guard is about the polls that repeat: most of them


def test_a_repeated_document_does_not_update_the_engine_again(engine_calls):
    doc = next(d for d in _polls("2524470") if d is not None and d["PLAYBYPLAY"]["LINES"])
    start_json((RECORDINGS / "2524470.package.json").read_text(encoding="utf-8"))
    first = json.loads(update_json(json.dumps(doc)))
    again = json.loads(update_json(json.dumps(doc)))
    assert len(engine_calls) == 1
    assert again == {**first, "alerts": []}                      # the alerts of the first one were already shown


def test_the_repeated_poll_is_still_a_frame_of_the_recording():
    docs = [d for d in _polls("2524470") if d is not None][:40]
    start_json((RECORDINGS / "2524470.package.json").read_text(encoding="utf-8"))
    begin_recording_json("2524470", "2026-10-10T14:55:03Z")
    for i, doc in enumerate(docs):
        update_json(json.dumps(doc), 10.0 * i)
    frames = json.loads(recording_json())["frames"]
    assert [f["t"] for f in frames] == [10.0 * i for i in range(len(docs))]


def test_a_change_of_alert_mode_computes_the_same_document_again(engine_calls):
    doc = next(d for d in _polls("2524470") if d is not None and d["PLAYBYPLAY"]["LINES"])
    start_json((RECORDINGS / "2524470.package.json").read_text(encoding="utf-8"))
    update_json(json.dumps(doc))
    set_mode_json("aggressive")
    update_json(json.dumps(doc))
    assert len(engine_calls) == 2


def test_a_repeated_reading_of_the_fbcyl_stream_is_not_computed_again_and_a_stale_one_in_between_does_not_break_it(engine_calls):
    ending = [r["body"] for r in json.loads(gzip.open(FIXTURES / "fbcyl_streaming_end_20261107.json.gz").read())["readings"]]
    session_module._SESSION = None
    package = json.loads((RECORDINGS / "2524470.package.json").read_text(encoding="utf-8"))
    start_json(json.dumps(package))
    best, stale = json.dumps(ending[2]), json.dumps(ending[3])          # 609 moves of the 4th period | 525 moves: goes back
    first = json.loads(update_streaming_json(best))
    assert json.loads(update_streaming_json(stale)) == {"stale": True}
    again = json.loads(update_streaming_json(best))
    assert len(engine_calls) == 1
    assert again["snapshot"] == first["snapshot"] and again["alerts"] == []


def test_playing_a_recording_builds_each_frame_once_and_not_again_while_it_lasts(monkeypatch):
    """The demo of a real recording asks for the match every few seconds of playback: a frame that has not changed is not rebuilt (#1180: it was copied twice per call)."""
    built = []
    real = RecordedFeed.document_at
    monkeypatch.setattr(RecordedFeed, "document_at", lambda self, t, endpoint=None: built.append(t) or real(self, t, endpoint))
    session = LiveSession((RECORDINGS / "2524470.package.json").read_text(encoding="utf-8"))
    info = session.load_recording((RECORDINGS / "2524470.rec.json.gz").read_bytes())
    start = info["start_at"]
    outputs = [session.play(start + dt) for dt in (0, 1, 2, 3)]          # four moments of the same frame (FEB is polled every ~10 s)
    assert [o["feed"] for o in outputs] == ["ok"] * 4 and len(built) == 1
    assert all(o["output"]["snapshot"] == outputs[0]["output"]["snapshot"] for o in outputs)
