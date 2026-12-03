"""The same instrumentation for the four publications (#1139): what each section and competition cost, what was reused and how big the publication is, in ``build-stats.json`` and in the summary of the step.

``BuildStats`` is the ``on_section(competition, section, seconds, reused)`` of every publication; ``finish`` writes the file next to the manifest and appends a table to ``GITHUB_STEP_SUMMARY``. The file changes
on every run (the seconds), so the workflows that skip the commit when nothing changed must not count it as a change.
"""
import json
from pathlib import Path

import pytest
import yaml

from src.local_data.build_stats import STATS, BuildStats

ROOT = Path(__file__).resolve().parent.parent


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _published(out):
    (out / "rows").mkdir(parents=True)
    (out / "rows" / "a.json").write_bytes(b"x" * 100)
    (out / "reports").mkdir()
    (out / "reports" / "b.json").write_bytes(b"y" * 30)
    (out / "index.json").write_bytes(b"{}")
    (out / ".git").mkdir()
    (out / ".git" / "HEAD").write_bytes(b"z" * 999)          # the clone of the branch is not what is published


def _run(out, monkeypatch, summary=None):
    if summary is None:
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    else:
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    clock = Clock()
    stats = BuildStats("web-data", clock=clock)
    stats("COMP_A", "rows", 2.0, False)
    stats("COMP_A", "shots", 0.0, True)
    stats("COMP_B", "rows", 3.5, False)
    stats("COMP_B", "reports", 10.0, False)
    clock.now += 20
    return stats.finish(out)


def test_it_writes_seconds_by_section_and_competition_reuse_and_size_next_to_the_manifest(tmp_path, monkeypatch):
    out = tmp_path / "web-out"
    _published(out)
    report = _run(out, monkeypatch)
    assert json.loads((out / STATS).read_text(encoding="utf-8")) == report
    assert report["publication"] == "web-data" and report["seconds"] == 20.0
    assert report["sections"] == {"reports": {"seconds": 10.0, "computed": 1, "reused": 0}, "rows": {"seconds": 5.5, "computed": 2, "reused": 0},
                                  "shots": {"seconds": 0.0, "computed": 0, "reused": 1}}
    assert report["competitions"] == {"COMP_A": 2.0, "COMP_B": 13.5}
    assert report["slowest"][:2] == [{"competition": "COMP_B", "section": "reports", "seconds": 10.0}, {"competition": "COMP_B", "section": "rows", "seconds": 3.5}]
    assert report["size"] == {"files": 3, "bytes": 132, "folders": {".": {"files": 1, "bytes": 2}, "reports": {"files": 1, "bytes": 30}, "rows": {"files": 1, "bytes": 100}}}


def test_a_second_finish_does_not_count_the_stats_file_it_wrote_before(tmp_path, monkeypatch):
    out = tmp_path / "web-out"
    _published(out)
    first = _run(out, monkeypatch)
    assert _run(out, monkeypatch)["size"] == first["size"]


def test_the_summary_of_the_step_gets_a_table_by_section_and_the_slowest(tmp_path, monkeypatch):
    out, summary = tmp_path / "web-out", tmp_path / "summary.md"
    _published(out)
    summary.write_text("previous step\n", encoding="utf-8")
    _run(out, monkeypatch, summary)
    text = summary.read_text(encoding="utf-8")
    assert text.startswith("previous step\n")                                   # appended, never replaced
    assert "## web-data" in text and "| reports | 1 | 0 | 10.0 |" in text and "| shots | 0 | 1 | 0.0 |" in text
    assert "COMP_B · reports" in text
    assert "| COMP_B | 13.5 |" in text and "| COMP_A | 2.0 |" in text                    # every competition, the slowest first (review of #1246)
    assert text.index("| COMP_B | 13.5 |") < text.index("| COMP_A | 2.0 |")


def test_an_empty_publication_still_writes_valid_stats(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    report = BuildStats("talent-data").finish(tmp_path / "missing")
    assert report["sections"] == {} and report["slowest"] == [] and report["size"] == {"files": 0, "bytes": 0, "folders": {}}
    assert (tmp_path / "missing" / STATS).is_file()


def _step(workflow, name):
    data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return next(s for job in data["jobs"].values() for s in job["steps"] if s.get("name") == name)


@pytest.mark.parametrize("workflow, step", [("web-data.yml", "Publish to the web-data branch"), ("web-data-ext.yml", "Publish to the web-data-ext branch"),
                                            ("talent-data.yml", "Publish to the talent-data branch")])
def test_a_run_where_only_the_stats_changed_does_not_publish_a_commit(workflow, step):
    """The seconds change on every run: counting ``build-stats.json`` as a change would push a commit (and a deploy of the branch) every time."""
    assert f"':(exclude){STATS}'" in _step(workflow, step)["run"]
