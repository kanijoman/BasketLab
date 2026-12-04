"""The crest and the photos of a team, published for the DOCX of the individual scouting (#717, 17a).

The DOCX is made in the browser for the rival of the week, so it needs that team's crest, the photo of each player and his date of birth and height (the server used to fetch them from the
FEB while it wrote the document; the FEB sends no CORS header, so the browser cannot). They are published **per team**, sealed for the competition and every club of it (as a rival scouting
is), for the **current season only**, reduced (a photo to 200 px high in JPEG on white, a crest to 128 px in PNG), and each one once.

FBCYL (#721) has the crest and a photo per player too, but not the date of birth nor the height (no public source): they are asked of the ESB of the federation, by team id (crest) and by the uuid of
the player (photo; it says which photo he has now, so it is asked every time, and the image is downloaded only if its size changed).

The publisher is the one that downloads, and only what changed: an image already in the previous publication is kept when its URL is the same and, on the day of its team (``reread_today``,
#1135: not on every run), the size the FEB announces (a ``HEAD``) is the one it had or cannot be had, since the FEB honours no conditional request (no ETag, a ``Last-Modified`` that is always
now); a new one is downloaded; the requests of all the teams of a competition share one pool, and a server that keeps failing is not asked again (``images_source``); identity (birth date, height) is scraped once, but the alta and the baja of the «Trayectoria» (#1082) are read again once a week per team (#1085: a baja comes after the first publication, but there are few and reading every page on each of the three daily publications cost 4 to 9 minutes).
"""
from __future__ import annotations

import base64
import io
import json
import re
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from src.live_prep.package_scopes import open_sealed, scope_key
from src.market.person_bio import scouting_identity
from src.live_prep.package_sealing import Sealer
from src.local_data.export import FORMAT
from src.local_data.images_source import BREAK_AFTER, FBCYL_ESB, TEAM_LOGO, Source  # noqa: F401  (re-exported: the publication and the tests take them from here)
from src.local_data.team_reports import report_scopes, seal_file
from src.utils.collection_utils import is_fbcyl

WORKERS = 8                  # the FEB answers in about a quarter of a second: a competition has ~300 images, so they are asked eight at a time (one pool for all its teams, #1135)
PHOTO_HEIGHT = 200
LOGO_HEIGHT = 128
_YEARS = re.compile(r"^\d{4}$")


def reduce_photo(raw: bytes) -> Optional[bytes]:
    """The photo as a JPEG of ``PHOTO_HEIGHT`` px at most, on white (the PNG ones carry transparency); ``None`` if it is not an image."""
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except Exception:  # noqa: BLE001
        return None
    rgba = image.convert("RGBA")
    page = Image.new("RGB", rgba.size, (255, 255, 255))
    page.paste(rgba, mask=rgba.split()[3])
    if page.height > PHOTO_HEIGHT:
        page = page.resize((max(1, round(page.width * PHOTO_HEIGHT / page.height)), PHOTO_HEIGHT), Image.LANCZOS)
    out = io.BytesIO()
    page.save(out, format="JPEG", quality=78, optimize=True)
    return out.getvalue()


def reduce_logo(raw: bytes) -> Optional[bytes]:
    """The crest as a PNG of ``LOGO_HEIGHT`` px at most, keeping its transparency; ``None`` if it is not an image."""
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except Exception:  # noqa: BLE001
        return None
    image = image.convert("RGBA")
    if image.height > LOGO_HEIGHT:
        image = image.resize((max(1, round(image.width * LOGO_HEIGHT / image.height)), LOGO_HEIGHT), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _data_url(kind: str, raw: bytes) -> str:
    return f"data:image/{kind};base64,{base64.b64encode(raw).decode('ascii')}"


RECENT_SEASONS = 2                                              # the seasons ``web-data`` publishes (#991)


def _season_of(name: str) -> str:
    """The leading years of a collection name (``2026_2027``, FBCYL's ``2026``); empty when it says none."""
    years = []
    for part in name.split("_"):
        if _YEARS.match(part):
            years.append(part)
        elif years:
            break
    return "_".join(years)


def _newest_seasons(names: Iterable[str], count: int) -> Dict[str, str]:
    """``{name: season}`` of the collections, with the dated ones kept only if their season is one of the ``count`` newest of their league (FEB and FBCYL write the season differently, ``2026_2027`` and
    ``2026``: each has its own newest) and the undated ones left out."""
    kept: Dict[str, str] = {}
    for family in (False, True):
        seasons = {name: _season_of(name) for name in names if is_fbcyl(name) is family}
        newest = set(sorted({s for s in seasons.values() if s}, reverse=True)[:count])
        kept.update({name: s for name, s in seasons.items() if s in newest and s})
    return kept


def current_season_collections(names: Iterable[str]) -> Set[str]:
    """The competitions of the newest season of each league among ``names`` (a season is the leading years of the name: ``2026_2027``, FBCYL's ``2026``)."""
    return set(_newest_seasons(list(names), 1))


def recent_season_collections(names: Iterable[str], count: int = 2) -> Set[str]:
    """What ``web-data`` publishes (#991): the competitions of the ``count`` newest seasons of each league among ``names`` (the league's, not each competition's own newest) and the collections that
    say no season, which are never guessed to be old. The rest stays in the private archive and in ``talent-data``."""
    names = list(names)
    return set(_newest_seasons(names, count)) | {n for n in names if not _season_of(n)}


def _fbcyl_team_sources(collection: Any) -> Dict[str, Dict[str, Any]]:
    """FBCYL: ``{teamIdExtern: {name, logo: None, fbcyl: True, players: {uuid: {name, no, photo: None}}}}``; neither the crest nor the photo are in the games (the ESB says where they are) and
    a player that came without uuid in every game cannot be asked for."""
    teams: Dict[str, Dict[str, Any]] = {}
    for doc in collection.find({}, {"stats.teams.teamIdExtern": 1, "stats.teams.name": 1, "stats.teams.players.uuid": 1, "stats.teams.players.name": 1, "stats.teams.players.dorsal": 1}).sort("_id", 1):
        for team in ((doc.get("stats") or {}).get("teams")) or []:
            if team.get("teamIdExtern") is None:
                continue
            entry = teams.setdefault(str(team["teamIdExtern"]), {"name": None, "logo": None, "fbcyl": True, "players": {}})
            entry["name"] = (team.get("name") or "").strip() or entry["name"]
            for player in team.get("players") or []:
                if player.get("uuid"):
                    entry["players"][str(player["uuid"])] = {"name": player.get("name"), "no": str(player["dorsal"]) if player.get("dorsal") is not None else None, "photo": None}
    return {tid: entry for tid, entry in teams.items() if entry["players"]}


def team_sources(collection: Any) -> Dict[str, Dict[str, Any]]:
    """``{team id: {name, logo, players: {player id: {name, no, photo}}}}`` as the last game of each says it (the photo URL is in ``player.logo``, as the server read it); FBCYL's by uuid."""
    if is_fbcyl(collection.name):
        return _fbcyl_team_sources(collection)
    teams: Dict[str, Dict[str, Any]] = {}
    projection = {"HEADER.TEAM": 1, "BOXSCORE.TEAM.id": 1, "BOXSCORE.TEAM.PLAYER.id": 1, "BOXSCORE.TEAM.PLAYER.no": 1, "BOXSCORE.TEAM.PLAYER.name": 1, "BOXSCORE.TEAM.PLAYER.logo": 1}
    for doc in collection.find({}, projection).sort("_id", 1):
        for team in (doc.get("HEADER") or {}).get("TEAM") or []:
            entry = teams.setdefault(str(team["id"]), {"name": None, "logo": None, "players": {}})
            entry["name"], entry["logo"] = team.get("name") or entry["name"], team.get("logo") or entry["logo"]
        for team in (doc.get("BOXSCORE") or {}).get("TEAM") or []:
            entry = teams.setdefault(str(team.get("id")), {"name": None, "logo": None, "players": {}})
            for player in team.get("PLAYER") or []:
                if player.get("id"):
                    url = player.get("logo") or ""
                    entry["players"][str(player["id"])] = {"name": player.get("name"), "no": player.get("no"), "photo": url if url.startswith("http") else None}
    return {tid: entry for tid, entry in teams.items() if entry["players"]}


def _previous(out_dir: Path, sealer: Sealer, collection: str, entry: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The payload of the previous publication of a team, opened with the key of the competition (the publisher holds the master); empty when there is none or it cannot be opened."""
    master = getattr(sealer, "master", None)
    if not entry or not master:
        return {}
    scope = f"competicion:{collection}"
    try:
        envelope = json.loads((out_dir / entry["file"]).read_text(encoding="utf-8"))
        return json.loads(open_sealed(envelope, entry["wraps"], {scope: scope_key(master, scope)}))
    except Exception:  # noqa: BLE001 - a missing or unreadable file is a team built from scratch
        return {}


def _image(url: Optional[str], kind: str, reduce: Callable[[bytes], Optional[bytes]], kept: Dict[str, Any], source: Source, check: bool = True) -> Tuple[Any, Optional[int]]:
    """``(the image, size the server announced)``: the previous copy (``kept``: its URL, size and data) when the URL is the same and, on the day it is checked (``check``, #1135), the
    size too, or the server cannot say it (a server down keeps what was published); else the one the store of images already has for that URL and size (another publication downloaded it,
    #1273); else downloaded and reduced; ``(None, None)`` when it cannot be had. The image is the reference to the store of images (``source.media``, #1273) or, without a store, a data URL."""
    if not url:
        return None, None
    media = getattr(source, "media", None)
    same = bool(kept.get("data")) and kept.get("url") == url
    known = not same and media is not None and url in media.known                  # only then its size is asked to reuse it: a new image costs one request, as before
    size = source.length(url) if (same and check) or known else None
    if same and (not check or size in (kept.get("size"), None)):
        if media is None:
            return kept["data"], kept["size"]
        if isinstance(kept["data"], dict):
            media.mark(url, kept["size"], kept["data"])
            return kept["data"], kept["size"]
        inside = base64.b64decode(kept["data"].split(",", 1)[1])               # a publication before the store had it inside: it moves to the store from that copy
        return media.put(inside, kind, url, kept["size"]), kept["size"]
    if media is not None and (found := media.reuse(url, size)) is not None:
        return found, size
    raw = source.get(url)
    reduced = reduce(raw) if raw else None
    if not reduced:
        return None, None
    return (media.put(reduced, kind, url, len(raw)) if media is not None else _data_url(kind, reduced)), len(raw)


def _first_photo(urls: List[Optional[str]], kept: Dict[str, Any], source: Source, check: bool) -> Tuple[Tuple[Optional[str], Optional[int]], Optional[str], List[str]]:
    """The photo of the first of ``urls`` that can be had (#1232: the preferred source first, the next when one has none), its URL (the preferred one when none can) and the URLs before it that could
    not: they are not asked again until the day of the team (``check``), when a photo that appeared takes its place."""
    urls = [u for u in urls if u]
    skip = set() if check else set(kept.get("missing") or [])
    missing: List[str] = []
    for url in urls:
        if url not in skip:
            image = _image(url, "jpeg", reduce_photo, kept, source, check)
            if image[0]:
                return image, url, missing
        missing.append(url)
    return (None, None), (urls[0] if urls else None), missing


REREAD_DAYS = 7              # the «Trayectoria» of a team is read again once in this many days (#1085); the day is spread by team so the files do not all change on the same one


def reread_today(team_id: str, today: date) -> bool:
    """Whether the pages of the players of this team are read again today: one day in ``REREAD_DAYS``, a different one for each team (stateless: nothing is stored to know it)."""
    return (today.toordinal() + zlib.crc32(str(team_id).encode("utf-8"))) % REREAD_DAYS == 0


def _stay(team_id: str, lines: Optional[List[Dict[str, Optional[str]]]], known: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """``(alta, baja)`` of the line of this team in the «Trayectoria» (#1082; the team id is the one of the season, so there is one line); the last publication's when the page could not be had; ``(None, None)`` with no line."""
    if lines is None:
        return known.get("alta"), known.get("baja")
    mine = [l for l in lines if l["team_id"] == str(team_id)]
    return (mine[-1]["alta"], mine[-1]["baja"]) if mine else (None, None)


def _page(kept: Dict[str, Any], known: Dict[str, Any]) -> Optional[Tuple[Optional[str], Optional[str]]]:
    """What the page of the player said (``(birth, height)``), kept apart from what the scouting shows (the highest height of every source, a birth of the sources where the page says none:
    worked out again on every publication, review of #1234). A publication before that kept only what it showed, which then was the page's. ``None``: never read."""
    if "page" in kept:
        return tuple(kept["page"])  # type: ignore[return-value]
    if "birth_date" in known or "height" in known:
        return known.get("birth_date"), known.get("height")
    return None


def team_payload(collection: str, team_id: str, team: Dict[str, Any], previous: Dict[str, Any], source: Source, workers: int = WORKERS, today: Optional[date] = None) -> Dict[str, Any]:
    """The images and the identity of a team: its crest and, per player, his photo, date of birth and height, and his alta and baja (read the first time he is seen and then once a week, ``reread_today``). ``previous`` is what the last publication said of the team;
    ``sources`` keeps, per image, the URL and the size the FEB announced, to tell next time whether it changed (asked on the day of the team too, #1135)."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return team_payload_later(collection, team_id, team, previous, source, pool, today)()


def team_payload_later(collection: str, team_id: str, team: Dict[str, Any], previous: Dict[str, Any], source: Source, pool: ThreadPoolExecutor,
                       today: Optional[date] = None) -> Callable[[], Dict[str, Any]]:
    """``team_payload`` with its requests handed to ``pool`` now and the payload made when it is called: the teams of a competition share one pool (#1135)."""
    old_sources = previous.get("sources") or {}
    fbcyl = bool(team.get("fbcyl"))
    logo_url = (source.team_logo_url(team_id) if fbcyl else team.get("logo") or source.default_logo(team_id))
    ordered = sorted(team["players"].items())
    due = reread_today(team_id, today or date.today())
    check = due or set(team["players"]) != set(previous.get("players") or {})        # the sizes of the images: on the day of the team or when its roster changed (#1135)

    def one(item: Tuple[str, Dict[str, Any]]) -> Tuple[Any, ...]:
        pid, player = item
        known = (previous.get("players") or {}).get(pid) or {}
        kept = {**((old_sources.get("players") or {}).get(pid) or {}), "data": known.get("photo")}
        urls = [source.photo_url(pid)] if fbcyl else source.photo_urls(collection, pid, player["photo"])
        photo, url, missing = _first_photo(urls, kept, source, check)
        if fbcyl:
            return photo, (None, None), url, (None, None), None, missing               # no page of the FBCYL to keep
        page = _page(((old_sources.get("players") or {}).get(pid) or {}), known) or source.identity(team_id, pid)
        identity = scouting_identity(page, source.candidates(pid))                    # the highest height of every source (#1101), worked out again on every publication
        seen = "alta" in known                                       # a player the last publication did not have is read now, whatever the day
        return photo, identity, url, _stay(team_id, source.trajectory(team_id, pid) if due or not seen else None, known), page, missing

    crest = pool.submit(_image, logo_url, "png", reduce_logo, {**(old_sources.get("logo") or {}), "data": previous.get("logo")}, source, check)
    pending = [pool.submit(one, item) for item in ordered]

    def payload() -> Dict[str, Any]:
        logo, logo_size = crest.result()
        players: Dict[str, Any] = {}
        sources: Dict[str, Any] = {"logo": {"url": logo_url, "size": logo_size}, "players": {}}
        for (pid, player), future in zip(ordered, pending):
            (photo, size), (birth, height), url, (alta, baja), page, missing = future.result()
            sources["players"][pid] = {"url": url, "size": size, **({"page": list(page)} if page is not None else {}), **({"missing": missing} if missing else {})}
            players[pid] = {"name": player["name"], "no": player["no"], "photo": photo, "birth_date": birth, "height": height, "alta": alta, "baja": baja}
        return {"format": FORMAT, "collection": collection, "team_id": team_id, "team": team["name"], "logo": logo, "players": players, "sources": sources}

    return payload


def seal_images(collection_handle: Any, collection: str, out_dir: Path, sealer: Sealer, old: Dict[Any, Dict[str, Any]], subdir: str = "",
                source: Optional[Source] = None, today: Optional[date] = None, members: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """The sealed file of every team of the competition (``old``: the previous entries by ``(collection, team id, mode, scope)``) and its entries, ``mode`` ``images``; the requests of all the
    teams share one pool (#1135); only ``members``, when given (#1136: the visitors of other conferences are in the games of a NCAA conference)."""
    source = source or Source()
    teams = {tid: team for tid, team in team_sources(collection_handle).items() if members is None or tid in members}
    team_ids = sorted(teams)
    entries = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        later = {team_id: team_payload_later(collection, team_id, teams[team_id], _previous(out_dir, sealer, collection, old.get((collection, team_id, "images", None))), source, pool, today)
                 for team_id in team_ids}
        payloads = {team_id: make() for team_id, make in later.items()}
    for team_id in team_ids:
        previous_entry = old.get((collection, team_id, "images", None))
        payload = payloads[team_id]
        fields = seal_file(out_dir, f"{collection}|images|{team_id}", json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True), report_scopes("rival", team_id, team_ids, collection),
                           sealer, previous_entry, subdir)
        entries.append({"collection": collection, "team_id": team_id, "team": teams[team_id]["name"] or team_id, "mode": "images", **fields})
    return entries
