"""The sealed store of images shared by Analytics and Talent (#1273; decision of 04/12/2026).

One file per image (``web-media`` branch), already reduced, encrypted with a key that comes from the master key and the content: the same image is the same file whoever writes it, never twice.
The store holds no key: the key of each image travels in the sealed documents that use it (the images of the scouting of a team, the photos of Talent), so whoever can open those sees it.
Each publication adds what is new (it never rewrites) and keeps its index (``index/<writer>.json``: the URL of the source -> the file, its size and the hash of its content); every writer reads
every index, so an image another one downloaded is not downloaded again.
"""
import base64
import hashlib
import io
import json

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image

from src.local_data.images_export import _image, reduce_photo
from src.local_data.media_store import MediaStore, open_media

MASTER = "media-master-for-the-tests"


def jpeg(colour="white", size=(300, 400)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "JPEG")
    return out.getvalue()


class _Net:
    """The servers of the images: ``have`` maps a URL to its bytes; every request is recorded."""

    def __init__(self, have):
        self.have, self.asked = have, []

    def get(self, url):
        self.asked.append(("get", url))
        return self.have.get(url)

    def length(self, url):
        self.asked.append(("head", url))
        return len(self.have[url]) if url in self.have else None


class TestTheStore:
    def test_the_same_image_is_the_same_file_and_key_whoever_writes_it(self, tmp_path):
        data = reduce_photo(jpeg())
        one = MediaStore(tmp_path, MASTER, "web-data").put(data, "jpeg")
        other = MediaStore(tmp_path, MASTER, "talent-data").put(data, "jpeg")
        assert one == other and len(list((tmp_path / "m").iterdir())) == 1

    def test_another_image_is_another_file(self, tmp_path):
        store = MediaStore(tmp_path, MASTER, "web-data")
        assert store.put(reduce_photo(jpeg("white")), "jpeg")["media"] != store.put(reduce_photo(jpeg("black")), "jpeg")["media"]

    def test_the_file_opens_with_the_key_of_its_reference_and_says_nothing_of_its_content(self, tmp_path):
        data = reduce_photo(jpeg())
        ref = MediaStore(tmp_path, MASTER, "web-data").put(data, "jpeg")
        raw = (tmp_path / ref["media"]).read_bytes()
        assert open_media(raw, ref["key"]) == data
        assert AESGCM(base64.b64decode(ref["key"])).decrypt(raw[:12], raw[12:], None) == data          # what the browser does: the IV first, then AES-GCM
        assert data not in raw and hashlib.sha256(data).hexdigest()[:16] not in ref["media"]
        assert set(ref) == {"media", "key", "type", "sha"} and ref["type"] == "jpeg"

    def test_a_key_of_another_master_does_not_open_it(self, tmp_path):
        data = reduce_photo(jpeg())
        ref = MediaStore(tmp_path, MASTER, "web-data").put(data, "jpeg")
        other = MediaStore(tmp_path / "x", "another-master-key", "web-data").put(data, "jpeg")
        assert other["key"] != ref["key"]
        with pytest.raises(Exception):
            open_media((tmp_path / ref["media"]).read_bytes(), other["key"])


class TestTheIndexes:
    def test_each_writer_says_what_it_used_and_the_others_reuse_it_without_downloading(self, tmp_path):
        url, photo = "https://imagenes.feb.es/foto.aspx?c=1", jpeg()
        first = MediaStore(tmp_path, MASTER, "web-data")
        net = _Net({url: photo})
        made, size = _image(url, "jpeg", reduce_photo, {}, _with(first, net))
        first.save_index()
        index = json.loads((tmp_path / "index" / "web-data.json").read_text(encoding="utf-8"))
        assert index["images"][url] == {"media": made["media"], "size": len(photo), "sha": made["sha"], "type": "jpeg"}
        second = MediaStore(tmp_path, MASTER, "talent-data")
        again = _Net({url: photo})
        assert _image(url, "jpeg", reduce_photo, {}, _with(second, again)) == (made, size)
        assert [kind for kind, _ in again.asked] == ["head"]                          # the size, to know it did not change: no download

    def test_an_image_that_changed_its_size_is_downloaded_again(self, tmp_path):
        url = "https://imagenes.feb.es/foto.aspx?c=1"
        first = MediaStore(tmp_path, MASTER, "web-data")
        made, _ = _image(url, "jpeg", reduce_photo, {}, _with(first, _Net({url: jpeg("white")})))
        first.save_index()
        second = MediaStore(tmp_path, MASTER, "web-data-ext")
        changed, _ = _image(url, "jpeg", reduce_photo, {}, _with(second, _Net({url: jpeg("black", (300, 401))})))
        assert changed["media"] != made["media"]

    def test_an_index_says_only_what_its_last_run_used(self, tmp_path):
        store = MediaStore(tmp_path, MASTER, "web-data")
        _image("https://a/1", "jpeg", reduce_photo, {}, _with(store, _Net({"https://a/1": jpeg()})))
        store.save_index()
        again = MediaStore(tmp_path, MASTER, "web-data")
        _image("https://a/2", "jpeg", reduce_photo, {}, _with(again, _Net({"https://a/2": jpeg("black")})))
        again.save_index()
        assert list(json.loads((tmp_path / "index" / "web-data.json").read_text(encoding="utf-8"))["images"]) == ["https://a/2"]

    def test_an_image_kept_from_the_last_publication_counts_as_used(self, tmp_path):
        url = "https://a/1"
        store = MediaStore(tmp_path, MASTER, "web-data")
        made, size = _image(url, "jpeg", reduce_photo, {}, _with(store, _Net({url: jpeg()})))
        again = MediaStore(tmp_path, MASTER, "web-data")
        net = _Net({url: jpeg()})
        assert _image(url, "jpeg", reduce_photo, {"url": url, "size": size, "data": made}, _with(again, net), check=False) == (made, size) and net.asked == []
        again.save_index()
        assert list(json.loads((tmp_path / "index" / "web-data.json").read_text(encoding="utf-8"))["images"]) == [url]


def test_without_a_store_the_image_goes_inside_the_document_as_before(tmp_path):
    from src.local_data.images_source import Source

    class _Plain(Source):
        def get(self, url):
            return jpeg()

        def length(self, url):
            return None

    data, _ = _image("https://a/1", "jpeg", reduce_photo, {}, _Plain())
    assert data.startswith("data:image/jpeg;base64,")


def _with(store, net):
    """A ``Source`` of the images with ``store`` (the network: ``net``)."""
    from src.local_data.images_source import Source

    class _Source(Source):
        def get(self, url):
            return net.get(url)

        def length(self, url):
            return net.length(url)

    source = _Source()
    source.media = store
    return source


def test_the_vector_the_web_reads_is_what_the_code_makes():
    """``tests/local_vectors/media_vector.json`` (``frontend/src/webdata/media.test.ts`` opens it): regenerate it with ``generate_media_vector.py``."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))
    import generate_media_vector

    assert json.loads((Path(__file__).resolve().parent / "local_vectors" / "media_vector.json").read_text(encoding="utf-8")) == generate_media_vector.build()


@pytest.mark.parametrize("check", [False, True])
def test_an_image_the_last_publication_had_inside_moves_to_the_store_without_downloading_it_regression(tmp_path, check):
    """The first publication with the store finds the images of the previous one inside its files (``data:``): kept as they were, they would never move to the store. They move from that
    copy, with no download, whether it is the day of the team (its size is asked and did not change) or not."""
    url = "https://imagenes.feb.es/foto.aspx?c=1"
    photo = jpeg()
    reduced = reduce_photo(photo)
    kept = {"url": url, "size": len(photo), "data": "data:image/jpeg;base64," + base64.b64encode(reduced).decode("ascii")}
    store = MediaStore(tmp_path, MASTER, "web-data")
    net = _Net({url: photo})
    ref, size = _image(url, "jpeg", reduce_photo, kept, _with(store, net), check=check)
    assert isinstance(ref, dict) and size == len(photo) and ("get", url) not in net.asked
    assert open_media((tmp_path / ref["media"]).read_bytes(), ref["key"]) == reduced
    store.save_index()
    assert list(json.loads((tmp_path / "index" / "web-data.json").read_text(encoding="utf-8"))["images"]) == [url]


def test_the_store_says_to_vercel_it_is_data_not_a_project_regression_1277(tmp_path):
    """Vercel builds every branch of the repository: ``web-media`` failed two deployments on every push until it carried the guard of the other branches of data (#906, #1277)."""
    from src.live_prep.publisher import VERCEL_GUARD

    store = MediaStore(tmp_path, MASTER, "web-data")
    store.save_index()
    assert json.loads((tmp_path / "frontend" / "vercel.json").read_text(encoding="utf-8")) == VERCEL_GUARD
