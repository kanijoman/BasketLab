"""The contract of the Talent publication (B2, #878): what the app reads of ``talent-data`` before it opens a sealed file, declared ONCE.

Same idea as ``local_data.contract`` (the one of ``web-data``) and the same checker, but its own manifest: one entry per competition and season (not per collection) and its own schema,
because it is published in its own branch by its own workflow. ``python run_web_contract.py`` writes ``frontend/src/market/contract.generated.ts`` (the shared ``Wrap`` and ``FileEntry``
are imported from the one of ``web-data``, not declared twice); a test fails when the file is behind.
"""
# no ``from __future__ import annotations``: with postponed annotations a TypedDict cannot see which keys are ``NotRequired``
from typing import Any, List, Literal, NotRequired, TypedDict, get_type_hints

from src.local_data.contract import ContractError, FileEntry, SourceFreshness, Wrap, _check, _ts_type

TALENT_SCHEMA = 1


class TalentZonesEntry(FileEntry):
    """The sealed shots by zone of a competition and season (#994): ``league`` and ``players`` (``<person_id>|<team_id>``) as ``[made, attempted]`` of the 10 zones of the engine, flattened."""
    wraps: List[Wrap]


class TalentCompetitionEntry(FileEntry):
    """The sealed rows of a competition and season (``players/``): one row per player, team and competition; the groups and phases of the competition are inside."""
    key: str
    league: Literal["feb", "fbcyl", "fiba", "ncaa"]          # #1330: the games of FIBA and NCAA are competitions of Talent
    competition: str
    season: str
    season_label: str
    players: int
    groups: List[str]
    wraps: List[Wrap]
    gender: NotRequired[Literal["F", "M"]]
    level: NotRequired[int]
    category: NotRequired[Literal["senior", "formacion"]]                      # #914: from the catalogue; absent when it does not know the competition
    age_group: NotRequired[Literal["U12", "U14", "U16", "U18"]]                  # only in formacion
    zones: NotRequired[TalentZonesEntry]                                       # #994: the shots by zone, a file of its own (the profile reads it, the search does not)
    competition_label: NotRequired[str]                                          # the name people read (the youth codes of FEB are not)


class TalentIdentitiesEntry(FileEntry):
    """The sealed ``identities`` file (#996): ``links`` (the id of a person in another source, or one FEB no longer uses, #1407, to the FEB one it IS) and ``by_feb`` (the competitions of the other sources with rows of each
    FEB person)."""
    wraps: List[Wrap]


class TalentEquivalencesEntry(FileEntry):
    """The sealed ``equivalences`` file (#891): per sex the levels of the senior competitions of FEB, their covariance, the noise and the reliability of one and of two seasons, the edges and the validation.
    ``usable`` says whether the range can be shown (the model beat not translating and its 80 % interval held); ``sexes`` which graphs it holds."""
    wraps: List[Wrap]
    usable: bool
    sexes: List[Literal["F", "M"]]


class TalentFormationEntry(FileEntry):
    """The sealed ``formation`` file (#893): per sex the coefficients and the noise of the index of the formation (what he would be in the senior game IF he gets there), the groups it speaks of and its validation.
    ``usable`` says whether the range can be shown; ``sexes`` which sexes it holds."""
    wraps: List[Wrap]
    usable: bool
    sexes: List[Literal["F", "M"]]


class TalentReviewEntry(FileEntry):
    """The sealed ``review`` file (#980): the links the staff has still to decide and the ones it decided, with their candidates in FEB (read-only; nothing is linked from it)."""
    wraps: List[Wrap]


class TalentLinksEntry(FileEntry):
    """The sealed ``links`` file (#1413): of each person with a profile, who she is in the other sources and under which other ids of FEB, by which rule and with what in common. Only for whoever can take a link back."""
    wraps: List[Wrap]


class TalentPersonsEntry(TypedDict):
    """The index person -> competitions (#1141): ``files`` are the ``shards`` sealed files (``players/``), in the order of their number; a person is in the one of the CRC-32 of his id modulo ``shards`` (``persons_publish.shard_of``) and
    each says ``{format, shard, persons: {person_id: [competition keys]}}``: the competitions where he has rows, so a profile opens only those."""
    shards: int
    files: List[TalentZonesEntry]


class TalentManifest(TypedDict):
    """``index.json`` of the ``talent-data`` branch: the only file that keeps its name. ``v`` and ``open_key`` are those of the live packages' index (the key of the ``abierto`` scope). ``scope`` is the one every
    file is sealed for and ``grants`` its key for each reader, wrapped with their own (``club:<id>`` or ``proyecto``, #1375); a publication from before #1375 has neither."""
    schema: int
    kind: Literal["talent"]
    v: int
    open_key: NotRequired[str]
    scope: NotRequired[str]
    grants: NotRequired[List[Wrap]]
    competitions: List[TalentCompetitionEntry]
    identities: NotRequired[TalentIdentitiesEntry]
    equivalences: NotRequired[TalentEquivalencesEntry]
    formation: NotRequired[TalentFormationEntry]
    review: NotRequired[TalentReviewEntry]
    links: NotRequired[TalentLinksEntry]
    persons: NotRequired[TalentPersonsEntry]
    photos: NotRequired[TalentPersonsEntry]          # #1274: the photo of the persons whose most recent source is an external one, in shards as ``persons``: ``{format, shard, photos: {person_id: {media, key, type, sha, source, season, url, size}}, missing}``
    sources: NotRequired[List[SourceFreshness]]      # #1251: when the refresh of the archive that Talent publishes from last tried and last worked (FEB and FBCYL, as in ``web-data``, #1147)


MODELS = (TalentZonesEntry, TalentCompetitionEntry, TalentIdentitiesEntry, TalentEquivalencesEntry, TalentFormationEntry, TalentReviewEntry, TalentLinksEntry, TalentPersonsEntry, TalentManifest)
FILE_ENTRIES = (TalentZonesEntry, TalentCompetitionEntry, TalentIdentitiesEntry, TalentEquivalencesEntry, TalentFormationEntry, TalentReviewEntry, TalentLinksEntry)


def validate_talent_manifest(manifest: Any) -> None:
    """Raise ``ContractError`` unless ``manifest`` is a ``TalentManifest`` of the current ``TALENT_SCHEMA``."""
    _check(manifest, TalentManifest, "manifest")
    if manifest["schema"] != TALENT_SCHEMA:
        raise ContractError(f"manifest.schema: {manifest['schema']} is not the schema {TALENT_SCHEMA} of this contract")


def render_typescript() -> str:
    out = ["// AUTO-GENERATED by run_web_contract.py from src/market/contract.py: do not edit (a test fails when it is behind).",
           f"// The shape of what BasketLab Talent reads of `talent-data` before it opens a sealed file (epic #872). Schema {TALENT_SCHEMA}.", "",
           "import type { FileEntry, SourceFreshness, Wrap } from '@/webdata/contract.generated'", "", f"export const TALENT_SCHEMA = {TALENT_SCHEMA}", ""]
    for model in MODELS:
        out.append(f"/** {(model.__doc__ or '').strip()} */")
        out.append(f"export interface {model.__name__}{' extends FileEntry' if model in FILE_ENTRIES else ''} {{")
        for key, hint in get_type_hints(model).items():
            if model in FILE_ENTRIES and key in FileEntry.__annotations__:
                continue
            out.append(f"  {key}{'' if key in model.__required_keys__ else '?'}: {_ts_type(hint)}")
        out += ["}", ""]
    return "\n".join(out).replace("kind: string", "kind: 'talent'")
