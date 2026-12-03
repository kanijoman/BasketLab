"""The engine reads only the lines it has not read before (#1179): a poll brings the whole play-by-play again, and reading every line was 62 % of the engine's time.

A line is kept read by its content: the same content is the same event; a corrected line (FEB changes lines while the match is on) is read again. Over the real recording of Zamora - Leon,
the second of two consecutive polls reads only what it brings new, and the engine says the same as when it reads every line again.
"""
from pathlib import Path

import pytest

from src.live_core import engine as engine_module
from src.live_core.engine import LiveEngine
from src.live_core.recorded_feed import RecordedFeed

RECORDINGS = Path(__file__).parent / "recordings"


@pytest.fixture(scope="module")
def polls():
    feed = RecordedFeed.loads((RECORDINGS / "2524470.rec.json.gz").read_bytes())
    t, out = 0.0, []
    while t <= feed.duration:
        doc = feed.document_at(t)
        if doc is not None and doc["PLAYBYPLAY"]["LINES"] and (not out or doc != out[-1]):
            out.append(doc)
        t += 10
    return out


@pytest.fixture
def parsed(monkeypatch):
    calls = []
    real = engine_module.parse_line
    monkeypatch.setattr(engine_module, "parse_line", lambda line: calls.append(line) or real(line))
    return calls


def _key(line):
    return tuple(sorted((k, str(v)) for k, v in line.items()))


def test_a_poll_reads_only_the_lines_it_brings_new(polls, parsed):
    engine = LiveEngine()
    before, after = polls[100], polls[101]
    engine.update(before)
    parsed.clear()
    engine.update(after)
    new = {_key(line) for line in after["PLAYBYPLAY"]["LINES"]} - {_key(line) for line in before["PLAYBYPLAY"]["LINES"]}
    assert 0 < len(parsed) == len(new)


def test_a_corrected_line_is_read_again_and_the_engine_follows_the_correction(polls, parsed):
    doc = polls[120]
    lines = doc["PLAYBYPLAY"]["LINES"]
    i = next(i for i, line in enumerate(lines) if "TIRO DE 3 ANOTADO" in str(line.get("text", "")).upper())
    corrected = {**doc, "PLAYBYPLAY": {**doc["PLAYBYPLAY"], "LINES": lines[:i] + [{**lines[i], "text": lines[i]["text"].upper().replace("TIRO DE 3", "TIRO DE 2")}] + lines[i + 1:]}}
    engine, fresh = LiveEngine(), LiveEngine()
    engine.update(doc)
    parsed.clear()
    got = engine.update(corrected)
    assert len(parsed) == 1
    assert got["score"] == fresh.update(corrected)["score"]


def test_over_the_whole_match_keeping_the_lines_read_changes_nothing_the_engine_says(polls):
    """The engine remembers the clock of the header between polls (FEB sends some without it), so it is not compared with a new engine at every poll but with itself reading every line
    again: the lines it keeps read must not change a thing. The live vectors (``tests/live_vectors``) guard the rest of the output."""
    kept, rereading = LiveEngine(), LiveEngine()
    for i, doc in enumerate(polls):
        rereading.forget_read_lines()
        assert kept.update(doc) == rereading.update(doc), i
