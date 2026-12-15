"""The file the staff export writes (``frontend/src/server/ops/linksFile.ts``, #1369) and the one the pipeline reads and writes (``link_decisions``) are the same bytes: the TypeScript side
tests against this very fixture (``linksFile.test.ts``), so the two formats cannot drift apart without one of the two tests failing."""
import json
from pathlib import Path

from src.market.link_decisions import dump_link_decisions, parse_link_decisions

FIXTURE = Path(__file__).parent / "fixtures" / "staff_links_decisions.json"


def test_the_export_of_the_staff_is_what_the_pipeline_would_write_itself():
    text = FIXTURE.read_text(encoding="utf-8")
    decisions = json.loads(text)["decisions"]
    assert parse_link_decisions(decisions) == decisions        # valid and already sorted
    assert dump_link_decisions(decisions) == text              # byte for byte: repeating the export changes nothing
