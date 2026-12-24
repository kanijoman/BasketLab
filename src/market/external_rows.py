"""The external side of the rows of Talent (#1330): what ``run_talent_data`` takes from the external archive so that the games of FIBA and NCAA are competitions like the FEB ones.

The collections of the sources that publish rows (``competitions.EXTERNAL_TALENT``) are restored into the database of the run WITHOUT the games that do not reconcile with their official box (they stay in
the archive flagged ``_reliable: false``, as ``external.publish`` does: they never enter a rate or a percentile), and the ``linked`` links of every source that publishes rows say which FEB person each
external player IS. Pure reads of the archive; nothing is written to it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from src.local_data.archive import MANIFEST, load_archive
from src.market.competitions import EXTERNAL_TALENT
from src.market.external_bio import read_person_links
from src.utils.collection_utils import source_of

LINKED_SOURCES = ("feb", "fbcyl", *EXTERNAL_TALENT)          # the sources whose players can be a person of FEB (under another id, those of FEB: #1407) and whose rows are published


def restore_external(root: Any, db: Any) -> List[str]:
    """The names, sorted, of the external collections that hold at least one reliable game once restored into ``db`` (a source with no archive adds none)."""
    names: List[str] = []
    for source in EXTERNAL_TALENT:
        folder = Path(root) / source
        if not (folder / MANIFEST).is_file():
            continue
        for name in load_archive(folder, db):
            if source_of(name) != source:
                continue
            db[name].delete_many({"_reliable": {"$ne": True}})
            if db[name].count_documents({}):
                names.append(name)
    return sorted(names)


def read_row_links(root: Any) -> Dict[str, str]:
    """``{external person id: FEB person id}`` of the ``linked`` links of every source that publishes rows (``links/<source>.json``; a missing file is nobody)."""
    links: Dict[str, str] = {}
    for source in LINKED_SOURCES:
        links.update(read_person_links(root, source))
    return links
