"""Regenerate ``media_vector.json`` (#1273): one photo kept in the store of images (``media_store.MediaStore``) with a fixed master key, so the web can check it opens what Python seals
(``frontend/src/webdata/media.test.ts``): the file as the ``web-media`` branch has it, its reference (what a sealed document carries) and the image. Everything is deterministic: the same code gives
the same bytes; ``test_local_media_store.py`` checks it is still what the code makes. ``python tests/local_vectors/generate_media_vector.py``.
"""
import base64
import io
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from PIL import Image  # noqa: E402

from src.local_data.images_export import reduce_photo  # noqa: E402
from src.local_data.media_store import MediaStore  # noqa: E402

OUT = HERE / "media_vector.json"
MASTER = "vector-master-secret-for-the-web-tests"          # the one of the other vectors: public on purpose, these are fixtures


def build() -> dict:
    raw = io.BytesIO()
    Image.new("RGB", (60, 80), (200, 30, 40)).save(raw, "JPEG")
    image = reduce_photo(raw.getvalue())
    with tempfile.TemporaryDirectory() as folder:
        ref = MediaStore(folder, MASTER, "vectors").put(image, "jpeg")
        stored = (Path(folder) / ref["media"]).read_bytes()
    return {"ref": ref, "file": base64.b64encode(stored).decode("ascii"), "image": base64.b64encode(image).decode("ascii")}


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
