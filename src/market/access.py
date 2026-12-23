"""Who can read the Talent publication (#1375, epic #1374): everybody while the beta is open and, always, the clubs with access and the administrator of the project.

* **The master key is of Talent alone** (``TALENT_MASTER_KEY``, decision of 23/12/2026): the function of Vercel that gives a club its key has it, so a leak there opens nothing of Live nor Analytics.
* **The files are sealed for one scope**, ``talent:<id>``, and the manifest says its name (``scope``) and gives its key to each reader in ``grants``, wrapped with the key of the reader: ``club:<id of
  the club>``, which the login gives to its members (``frontend/src/server/talent``), or ``proyecto``, the administrator's. A grant is some 150 bytes per club; a wrap per file and club would be 55 KB
  per club in the file every visit downloads (377 files, measured on 23/12/2026).
* A new club is one more grant and no file changes. A previous publication that was sealed with another master cannot be read by anybody of this one: the scope is new and every file is sealed again.
"""
from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

from src.live_prep.package_scopes import scope_key, unwrap_key, wrap_key
from src.live_prep.package_sealing import ScopedSealer

SCOPE = "talent"                                    # what the files ask to be sealed for: the scope of the publication, ``talent:<id>``
PROJECT = "proyecto"
CLUBS = Path("decisions") / "clubs.json"
FORMAT = 1
MIN_MASTER = 32
_CLUB = re.compile(r"[A-Za-z0-9-]{1,64}")


def master_of(env: Mapping[str, str]) -> str:
    """The master key of Talent in ``env``, without the blanks a copy and paste leaves around it."""
    master = env.get("TALENT_MASTER_KEY", "").strip()
    if len(master) < MIN_MASTER:
        raise ValueError(f"TALENT_MASTER_KEY must have at least {MIN_MASTER} characters")
    return master


def read_clubs(root: Union[str, Path, None]) -> Optional[List[str]]:
    """The ids of the clubs with access: ``decisions/clubs.json`` of the external archive at ``root``, which ``talent-staff-data.yml`` exports (ids alone: no names, no people). ``None`` when nobody has
    said them; a file that is not one fails, because taking it for «no clubs» would leave every club out."""
    path = Path(root) / CLUBS if root else None
    if path is None or not path.exists():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    clubs = document.get("clubs") if isinstance(document, dict) and document.get("format") == FORMAT else None
    if not isinstance(clubs, list) or not all(isinstance(c, str) and _CLUB.fullmatch(c) for c in clubs):
        raise ValueError(f"{path}: an object with format {FORMAT} and the ids of the clubs is expected")
    return sorted(set(clubs))


class TalentSealer(ScopedSealer):
    """The sealer of one publication: what is sealed for ``talent`` is sealed for its ``scope``, and the index says which one it is and gives its key to the readers (``grants``)."""

    def __init__(self, base: ScopedSealer, scope: str, grants: List[Dict[str, str]]) -> None:
        super().__init__(base.master, base.open_access, base.extra_scopes, base.monthly, base.now)
        self.scope, self.grants = scope, grants

    def scopes_for(self, scopes: Sequence[str]) -> List[str]:
        return super().scopes_for([self.scope if s == SCOPE else s for s in scopes])

    def index_extra(self) -> Dict[str, Any]:
        return {**super().index_extra(), "scope": self.scope, "grants": self.grants}


def talent_sealer(base: ScopedSealer, clubs: Optional[Sequence[str]], previous: Mapping[str, Any]) -> TalentSealer:
    """The sealer of the publication that follows ``previous`` (its manifest, ``{}`` when there is none) with access for ``clubs`` (``None``: the ones it had). What serves of the previous one stays, so
    the same clubs are the same manifest: its scope, when it was sealed with this master, and its grants."""
    kept = {g["scope"]: g for g in previous.get("grants") or []}
    readers = [PROJECT, *(f"club:{c}" for c in sorted(set(clubs)))] if clubs is not None else [PROJECT, *(s for s in kept if s != PROJECT)]
    scope = str(previous.get("scope") or "")
    ours = PROJECT in kept and unwrap_key(kept[PROJECT], scope_key(base.master, PROJECT)) == scope_key(base.master, scope)
    if not ours:
        scope, kept = f"{SCOPE}:{secrets.token_hex(8)}", {}
    return TalentSealer(base, scope, [kept.get(r) or wrap_key(scope_key(base.master, scope), r, scope_key(base.master, r)) for r in readers])
