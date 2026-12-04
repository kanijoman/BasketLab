"""The sealed store of images shared by Analytics and Talent (#1273; decision of 04/12/2026): the ``web-media`` branch.

* **One file per image** (``m/<name>.bin``), already reduced (``images_export.reduce_*``): the IV (12 bytes) and the image encrypted with AES-GCM. Key, IV and name come from the master key and the hash of the
  content (HMAC), so the same image is the same file whoever writes it (never twice), and the name says nothing of the content. With a key per content the fixed IV is never used for two images.
* **No key in the store**: ``put`` returns the reference (``{media, key, type, sha}``) that goes inside the sealed document that uses the image (the images of the scouting of a team, the photos of
  Talent): whoever can open that document sees the image; nobody else.
* **The indexes** (``index/<writer>.json``): each publication (``web-data``, ``web-data-ext``, ``talent-data``) says the URL of the source of every image it used in its last run, with its file, size and
  hash, and reads those of every writer: an image another one downloaded is not downloaded again (its size is asked, as ``images_export`` does). A writer adds files and rewrites only its own index, so two
  publications never touch the same file; the cleaning of what nobody uses is #1275.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FORMAT = 1
_LABEL = b"basketlab-media-v1"


def open_media(raw: bytes, key: str) -> bytes:
    """The image of a file of the store, with the key of its reference."""
    return AESGCM(base64.b64decode(key)).decrypt(raw[:12], raw[12:], None)


class MediaStore:
    def __init__(self, root: Any, master: str, writer: str) -> None:
        self.root, self.writer = Path(root), writer
        self._secret = hmac.new(master.encode("utf-8"), _LABEL, hashlib.sha256).digest()          # never the master itself
        self._lock = threading.Lock()
        self.known: Dict[str, Dict[str, Any]] = {}                                                # every writer's: the URL of the source -> its entry
        for path in sorted((self.root / "index").glob("*.json")):
            self.known.update(json.loads(path.read_text(encoding="utf-8")).get("images") or {})
        self.used: Dict[str, Dict[str, Any]] = {}                                                 # this run's

    def _derive(self, what: str, sha: str) -> bytes:
        return hmac.new(self._secret, f"{what}|{sha}".encode("utf-8"), hashlib.sha256).digest()

    def _ref(self, sha: str, kind: str) -> Dict[str, Any]:
        return {"media": f"m/{self._derive('name', sha).hex()[:32]}.bin", "key": base64.b64encode(self._derive("key", sha)).decode("ascii"), "type": kind, "sha": sha}

    def put(self, data: bytes, kind: str, url: Optional[str] = None, size: Optional[int] = None) -> Dict[str, Any]:
        """Keep ``data`` (``kind``: ``jpeg`` or ``png``) and return its reference; ``url`` and ``size`` (what the server of the source said) go to the index of this writer."""
        sha = hashlib.sha256(data).hexdigest()
        ref = self._ref(sha, kind)
        path = self.root / ref["media"]
        if not path.is_file():
            iv = self._derive("iv", sha)[:12]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(iv + AESGCM(base64.b64decode(ref["key"])).encrypt(iv, data, None))
        if url:
            self.mark(url, size, ref)
        return ref

    def mark(self, url: str, size: Optional[int], ref: Dict[str, Any]) -> None:
        """``url`` (of ``size``) is the image of ``ref`` in this run: an image kept from the last publication counts too."""
        with self._lock:
            self.used[url] = {"media": ref["media"], "size": size, "sha": ref["sha"], "type": ref["type"]}

    def reuse(self, url: str, size: Optional[int]) -> Optional[Dict[str, Any]]:
        """The reference of the image some writer already keeps for ``url`` with that ``size``, or ``None``."""
        entry = self.known.get(url)
        if size is None or not entry or entry.get("size") != size or not (self.root / entry["media"]).is_file():
            return None
        ref = self._ref(entry["sha"], entry["type"])
        self.mark(url, size, ref)
        return ref

    def save_index(self) -> None:
        """Write the index of this writer (what its run used, nothing else) and the guard that tells Vercel this branch is data, not a project, as the other branches of data (#906, #1277)."""
        from src.live_prep.publisher import VERCEL_GUARD

        guard = self.root / "frontend" / "vercel.json"
        guard.parent.mkdir(parents=True, exist_ok=True)
        guard.write_text(json.dumps(VERCEL_GUARD, indent=1), encoding="utf-8")
        path = self.root / "index" / f"{self.writer}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"format": FORMAT, "writer": self.writer, "images": dict(sorted(self.used.items()))}, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
