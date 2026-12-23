"""The notes of the Live release by feature, from the app's CHANGELOG (issue #1381; the same scheme as AportIQ #338).

Each pull request that changes what the staff notices writes one line in ``apps/live-android/CHANGELOG.md``, at the end of
«Sin publicar»: ``- [Novedad] …``, ``- [Mejora] …`` or ``- [Corrección] …``, in plain Spanish and without issue numbers. The release
takes the lines that are new since the previous tag, groups them, and the notes for Play are the same lines within 500 characters.
``live_android_release.py`` holds the commands (``changelog``, ``app-notes``); this module, the reading and the rendering.

Standard library only: it runs in CI without installing anything.
"""
from __future__ import annotations

import re
import subprocess
from typing import Callable, List, Optional, Sequence, Tuple

CHANGELOG = "apps/live-android/CHANGELOG.md"
MAX_ENTRY_LENGTH = 90          # characters of one line: about five fit in the 500 of Play
NOTES_LIMIT = 500              # characters Play Console accepts in the notes of a release, per language
CATEGORIES = (("Novedad", "Novedades"), ("Mejora", "Mejoras"), ("Corrección", "Correcciones"))
_OTHER_HEADING = "Otros cambios"
_ENTRY = re.compile(r"^- \[([^\]]+)\]\s+(.+?)\s*$")
_TAG = re.compile(r"^live-android-v(\d+)\.(\d+)\.(\d+)$")
_SECTION_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

Entry = Tuple[str, str]          # (category, text)
Version = Tuple[int, int, int]


def _version(pattern: "re.Pattern[str]", text: str) -> Optional[Version]:
    found = pattern.match(text.strip())
    return (int(found.group(1)), int(found.group(2)), int(found.group(3))) if found else None


def parse(text: str) -> List[Tuple[str, str, str]]:
    """``(section, category, text)`` of every line of a CHANGELOG; ``section`` is its ``## `` heading."""
    entries: List[Tuple[str, str, str]] = []
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        elif found := _ENTRY.match(line.strip()):
            entries.append((section, found.group(1).strip(), found.group(2).strip()))
    return entries


def _at(run_git: Callable[..., str], ref: str) -> List[Tuple[str, str, str]]:
    return parse(run_git("show", f"{ref}:{CHANGELOG}"))


def _exists_with_changelog(run_git: Callable[..., str], ref: str) -> bool:
    """Does ``ref`` have the CHANGELOG? A ref missing from the clone raises: only the file may be missing (before #1381 there was none)."""
    run_git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    try:
        run_git("cat-file", "-e", f"{ref}:{CHANGELOG}")
    except subprocess.CalledProcessError:
        return False
    return True


def changelog_entries(run_git: Callable[..., str], since: Optional[str], until: str = "HEAD") -> List[Entry]:
    """What is new in the CHANGELOG at ``until`` since the tag ``since`` (every line when there is no previous tag): in «Sin publicar»
    or in a version section newer than ``since``, and not already there at ``since``. A ``since`` or ``until`` missing from the clone
    raises ``CalledProcessError``: an unreadable history is an error, never an empty one (the 0.13.0 release, #1381)."""
    if since:
        run_git("rev-parse", "--verify", "--quiet", f"{since}^{{commit}}")      # a missing previous tag is an error even with no CHANGELOG yet
    if not _exists_with_changelog(run_git, until):
        return []
    entries = _at(run_git, until)
    if not since:
        return [(c, t) for _, c, t in entries]
    before = {(c, t) for _, c, t in _at(run_git, since)} if _exists_with_changelog(run_git, since) else set()
    last = _version(_TAG, since)
    fresh = []
    for section, category, text in entries:
        version = _version(_SECTION_VERSION, section)
        if (version is None or (last is not None and version > last)) and (category, text) not in before:
            fresh.append((category, text))
    return fresh


def by_importance(entries: Sequence[Entry]) -> List[Entry]:
    """New things, then improvements, then fixes (then any other kind), each in the order they were written."""
    rank = {category: i for i, (category, _) in enumerate(CATEGORIES)}
    return sorted(entries, key=lambda e: rank.get(e[0], len(CATEGORIES)))


def long_entries(text: str, size: int = MAX_ENTRY_LENGTH) -> List[str]:
    """The texts of the lines longer than ``size``, which would leave the notes of Play short."""
    return [t for _, _, t in parse(text) if len(t) > size]


def _render(groups: Sequence[Tuple[str, Sequence[str]]]) -> str:
    return "\n".join(f"## {heading}\n" + "".join(f"- {t}\n" for t in texts) for heading, texts in groups if texts)


def render_release_notes(entries: Sequence[Entry], limit: Optional[int] = NOTES_LIMIT) -> str:
    """The lines grouped (new things, improvements, fixes), each group only when it has lines. Within ``limit`` characters (``None``:
    no limit) it keeps whole bullets in that order and counts the rest in a last line."""
    known = {category for category, _ in CATEGORIES}
    groups = [(heading, [t for c, t in entries if c == category]) for category, heading in CATEGORIES]
    groups.append((_OTHER_HEADING, [t for c, t in entries if c not in known]))
    full = _render(groups)
    if limit is None or len(full) <= limit:
        return full
    reserve = len(f"\n… y {len(entries)} cambios más\n")          # the count of the rest, however many digits it takes
    kept: List[Tuple[str, List[str]]] = []
    count, full_stop = 0, False
    for heading, texts in groups:
        picked: List[str] = []
        kept.append((heading, picked))
        for text in texts:
            picked.append(text)
            if len(_render(kept)) + reserve > limit:
                picked.pop()
                full_stop = True
                break
            count += 1
        if full_stop:
            break
    return _render(kept) + f"\n… y {len(entries) - count} cambios más\n"


def release_body(user_notes: str, generated: str, full_notes: str = "") -> str:
    """The body of the GitHub release: the notes for the staff first, then folded every line (when the notes were cut) and the
    technical list of pull requests."""
    parts = [user_notes]
    if full_notes and full_notes != user_notes:
        parts.append(f"\n<details><summary>Todos los cambios</summary>\n\n{full_notes.strip()}\n\n</details>\n")
    if generated.strip():
        parts.append(f"\n<details><summary>Cambios técnicos</summary>\n\n{generated.strip()}\n\n</details>\n")
    return "".join(parts)
