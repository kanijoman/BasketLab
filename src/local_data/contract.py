"""The contract of ``web-data`` (#328): what the browser reads, declared ONCE.

``index.json`` (``WebDataManifest``) and the index of the reports of each competition (``ReportIndex``) are what a client needs before it opens a sealed
file. This module is their single description: the exporter writes them, ``validate_*`` checks a publication against it and ``render_typescript``
generates ``frontend/src/webdata/contract.generated.ts`` (``python run_web_contract.py``; a test fails when the file is behind). The rows (``export``)
and the reports' own shape are pinned by the committed publication and the parity vectors instead, not by this module.
"""
# no ``from __future__ import annotations``: with postponed annotations a TypedDict cannot see which keys are ``NotRequired``
import typing
from typing import Any, List, Literal, NotRequired, TypedDict, get_args, get_origin, get_type_hints

SCHEMA = 2           # the root ``index.json`` and one manifest per competition (#1140); 1 was the whole manifest in ``index.json`` (a reader keeps understanding it while the branch changes over)
LEGACY_SCHEMA = 1


class Wrap(TypedDict):
    """The key of a sealed file, wrapped for one scope (``abierto``, ``club:<id>``, ``competicion:<collection>``...)."""
    scope: str
    iv: str
    key: str


class FileEntry(TypedDict):
    """A file of the publication: its path, its size and the sha256 of its content (the name carries the start of the hash)."""
    file: str
    bytes: int
    sha256: str


class RowsEntry(FileEntry):
    """The sealed rows of a competition (``rows/``), or its sealed ``DERIVED`` per game (``derived/``, #676), its shots (``shots/``, #685) or the rotation analysis of its teams
    (``rotations/``, #684; ``games`` counts its teams) the list and analysis of its matches (``matches/``, #677), or the possessions page (``possessions/``) and its per-possession CSV (``possession_csv/``, #679), or the per-game counters of the lineups of its teams (``lineups/``, #686; ``games`` counts its teams) or the IN/OUT analysis of its players (``inout/``, #678, FEB; ``games`` counts its players) or the consistency of its players (``consistency/``, #709; ``games`` counts its players) or the rival-adjusted figures of its teams (``rival_adjusted/``, #710; ``games`` counts its teams) or its calendar (``calendar/``, #842: every match with its round, kick-off and score; ``games`` counts its matches; only the competitions of the newest season) or the Kalman ratings of the whole season of its source (``ratings/``, #1101: NCAA, every conference of a sex and season; ``games`` counts the games): same entry, other content."""
    collection: str
    league: Literal["feb", "fbcyl", "acb", "euroleague", "fiba", "ncaa"]     # the source of the data (#884: the external sources are competitions of their own)
    games: int
    wraps: List[Wrap]
    category: NotRequired[Literal["senior", "formacion"]]     # #914: from the catalogue (the selector groups the competitions with it)
    age_group: NotRequired[Literal["U12", "U14", "U16", "U18"]]     # only in formacion
    competition_label: NotRequired[str]        # the name people read (the youth codes of FEB are not)
    group_label: NotRequired[str]              # FBCYL (#920): the group as the site writes it, since the name of its collection is not readable
    members: NotRequired[List[str]]            # NCAA (#1103): the team ids a conference lists (the visitors of other conferences are in its rows but not in its lists)
    gender: NotRequired[Literal["F", "M"]]     # the family of the competition (women's / men's), when it is known (#843): the win probability is calibrated per family


class CompetitionInfo(TypedDict):
    """What the root ``index.json`` says of a competition (#1140): what the selector and the lists read (name, source, games, gender, category, labels, members) and where its own manifest is
    (``competitions/``). The files of its rows, sections and reports, with their wraps, are in that manifest: they were 1.6 of the 3.1 MB that every session downloaded first."""
    collection: str
    league: Literal["feb", "fbcyl", "acb", "euroleague", "fiba", "ncaa"]
    games: int
    manifest: FileEntry
    category: NotRequired[Literal["senior", "formacion"]]
    age_group: NotRequired[Literal["U12", "U14", "U16", "U18"]]
    competition_label: NotRequired[str]
    group_label: NotRequired[str]
    members: NotRequired[List[str]]
    gender: NotRequired[Literal["F", "M"]]


class ReportIndexEntry(FileEntry):
    """The (plain) index of the sealed reports of a competition (``reports/``)."""
    collection: str
    teams: int


class SourceFreshness(TypedDict):
    """How fresh the data of a source is (#884, ``web-data-ext``; #1147, FEB and FBCYL in ``web-data``): its last run (``state`` ``ok`` or ``failed``), when it last worked, and how many games it holds, how many do not reconcile with their
    official box (kept in the archive, never published) and how many were published. A failed run still publishes the rows of the last good one: the web says «data from <last_ok>»."""
    source: Literal["acb", "euroleague", "fiba", "ncaa", "feb", "fbcyl"]
    state: str
    ok: bool
    last_ok: NotRequired[str]
    finished: NotRequired[str]
    games: NotRequired[int]                # the external sources count their games; FEB and FBCYL (#1147: only when the refresh last tried and when it worked) do not
    unreliable: NotRequired[int]
    published: NotRequired[int]


class WebDataManifest(TypedDict):
    """The WHOLE manifest of a publication (#640): what ``index.json`` was in schema 1 and what ``publish_web_data`` builds and returns now (``split_manifest.read_logical`` rebuilds it from the root and the manifests of the
    competitions). ``v`` and ``open_key`` are those of the live packages' index (the key of the ``abierto`` scope)."""
    schema: int
    v: int
    open_key: NotRequired[str]
    sources: NotRequired[List[SourceFreshness]]     # the freshness of FEB and FBCYL (``web-data``, #1147) or of the external sources (``web-data-ext``, #884)
    rows: List[RowsEntry]
    derived: NotRequired[List[RowsEntry]]
    shots: NotRequired[List[RowsEntry]]
    rotations: NotRequired[List[RowsEntry]]
    matches: NotRequired[List[RowsEntry]]
    possessions: NotRequired[List[RowsEntry]]
    possession_csv: NotRequired[List[RowsEntry]]
    lineups: NotRequired[List[RowsEntry]]
    inout: NotRequired[List[RowsEntry]]
    consistency: NotRequired[List[RowsEntry]]
    rival_adjusted: NotRequired[List[RowsEntry]]
    assist_connections: NotRequired[List[RowsEntry]]
    calendar: NotRequired[List[RowsEntry]]
    ratings: NotRequired[List[RowsEntry]]
    seeds: NotRequired[List[RowsEntry]]
    reports: List[ReportIndexEntry]


class CompetitionSections(TypedDict):
    """The files of a competition besides its rows (the sections), when it has them."""
    derived: NotRequired[RowsEntry]
    shots: NotRequired[RowsEntry]
    rotations: NotRequired[RowsEntry]
    matches: NotRequired[RowsEntry]
    possessions: NotRequired[RowsEntry]
    possession_csv: NotRequired[RowsEntry]
    lineups: NotRequired[RowsEntry]
    inout: NotRequired[RowsEntry]
    consistency: NotRequired[RowsEntry]
    rival_adjusted: NotRequired[RowsEntry]
    assist_connections: NotRequired[RowsEntry]
    calendar: NotRequired[RowsEntry]
    ratings: NotRequired[RowsEntry]
    seeds: NotRequired[RowsEntry]


SECTION_NAMES = tuple(CompetitionSections.__annotations__)


class CompetitionManifest(TypedDict):
    """The manifest of ONE competition (#1140, ``competitions/``, plain, named after its hash): its sealed rows, its sections and the index of its reports."""
    collection: str
    rows: RowsEntry
    sections: CompetitionSections
    reports: NotRequired[ReportIndexEntry]      # every publication has one; the reader says «no reports» for a competition that has none


class WebDataRoot(TypedDict):
    """``index.json`` (schema 2, #1140): the only file that keeps its name. ``v`` and ``open_key`` are those of the live packages' index (the key of the ``abierto`` scope)."""
    schema: int
    v: int
    open_key: NotRequired[str]
    sources: NotRequired[List[SourceFreshness]]
    rows: List[CompetitionInfo]


class ReportEntry(FileEntry):
    """One sealed report: its team, its mode and the wraps of its key. ``images`` is the crest and the photos of a team for the DOCX of the individual scouting (#717; ``team_id`` is the team it is about); ``scouting`` is the full scouting of the rival (#638) and then ``scope`` says which
    games it counts: ``liga`` (the league), ``copa`` (the cups of the season) or ``todo`` (both)."""
    team_id: str
    team: str
    mode: Literal["own", "rival", "scouting", "images"]
    scope: NotRequired[Literal["liga", "copa", "todo"]]
    wraps: List[Wrap]


class ReportIndex(TypedDict):
    """The index of the reports of one competition."""
    collection: str
    reports: List[ReportEntry]


MODELS = (Wrap, FileEntry, RowsEntry, CompetitionInfo, ReportIndexEntry, SourceFreshness, WebDataManifest, CompetitionSections, CompetitionManifest, WebDataRoot, ReportEntry, ReportIndex)


class ContractError(ValueError):
    """A publication that does not satisfy the contract; the message says where."""


def _check(value: Any, hint: Any, path: str) -> None:
    origin = get_origin(hint)
    if origin is Literal:
        if value not in get_args(hint):
            raise ContractError(f"{path}: {value!r} is not one of {list(get_args(hint))}")
    elif origin in (list, List):
        if not isinstance(value, list):
            raise ContractError(f"{path}: a list was expected, not {type(value).__name__}")
        for i, item in enumerate(value):
            _check(item, get_args(hint)[0], f"{path}[{i}]")
    elif typing.is_typeddict(hint):
        if not isinstance(value, dict):
            raise ContractError(f"{path}: an object was expected, not {type(value).__name__}")
        hints = get_type_hints(hint)
        for key in hint.__required_keys__:
            if key not in value:
                raise ContractError(f"{path}: the key {key!r} is missing")
        for key, item in value.items():
            if key in hints:
                _check(item, hints[key], f"{path}.{key}")
    elif hint is bool:
        if not isinstance(value, bool):
            raise ContractError(f"{path}: a boolean was expected")
    elif hint is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ContractError(f"{path}: an integer was expected, not {type(value).__name__} ({value!r})")
    elif hint is str:
        if not isinstance(value, str):
            raise ContractError(f"{path}: a string was expected, not {type(value).__name__}")


def validate_manifest(manifest: Any) -> None:
    """Raise ``ContractError`` unless ``manifest`` is a ``WebDataManifest`` of the current ``SCHEMA``."""
    _check(manifest, WebDataManifest, "manifest")
    if manifest["schema"] != SCHEMA:
        raise ContractError(f"manifest.schema: {manifest['schema']} is not the schema {SCHEMA} of this contract")


def validate_root(root: Any) -> None:
    """Raise ``ContractError`` unless ``root`` is a ``WebDataRoot`` (the ``index.json`` of schema 2)."""
    _check(root, WebDataRoot, "root")
    if root["schema"] != SCHEMA:
        raise ContractError(f"root.schema: {root['schema']} is not the schema {SCHEMA} of this contract")


def validate_competition(manifest: Any) -> None:
    """Raise ``ContractError`` unless ``manifest`` is the ``CompetitionManifest`` of a competition."""
    _check(manifest, CompetitionManifest, "competition manifest")


def validate_report_index(index: Any) -> None:
    _check(index, ReportIndex, "report index")


def _ts_type(hint: Any) -> str:
    origin = get_origin(hint)
    if origin is Literal:
        return " | ".join(f"'{value}'" for value in get_args(hint))
    if origin in (list, List):
        inner = _ts_type(get_args(hint)[0])
        return f"({inner})[]" if " | " in inner else f"{inner}[]"
    if typing.is_typeddict(hint):
        return hint.__name__
    return {str: "string", int: "number", float: "number", bool: "boolean"}[hint]


def render_typescript() -> str:
    """The TypeScript types of the contract (every interface flattened: the browser has no use for the inheritance of the Python side)."""
    out = ["// AUTO-GENERATED by run_web_contract.py from src/local_data/contract.py: do not edit (a test fails when it is behind).",
           f"// The shape of what the web reads of `web-data` before it opens a sealed file (issue #328). Schema {SCHEMA}.", "",
           f"export const WEB_DATA_SCHEMA = {SCHEMA}", f"export const WEB_DATA_LEGACY_SCHEMA = {LEGACY_SCHEMA}", ""]
    for model in MODELS:
        out.append(f"/** {(model.__doc__ or '').strip()} */")
        out.append(f"export interface {model.__name__} {{")
        for key, hint in get_type_hints(model).items():
            out.append(f"  {key}{'' if key in model.__required_keys__ else '?'}: {_ts_type(hint)}")
        out += ["}", ""]
    return "\n".join(out)
