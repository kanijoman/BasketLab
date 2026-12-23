"""Who can read the Talent publication (#1375): every club with a key of its own, that the login gives, and the administrator of the project with another.

The files are sealed for ONE scope (``talent:<id>``) and the manifest gives its key to each reader wrapped with their own (``grants``): a wrap per file and club would add 55 KB per club to the manifest every
visit downloads (377 files, 23/12/2026). Everything runs over a real publication (the small leagues of FEB and FBCYL of the vectors) and is read as the browser reads it."""
import copy
import gzip
import io
import json
import sys
import urllib.parse
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "local_vectors"))

import generate_talent_data as vectors  # noqa: E402
import src.market.publish as talent_publish  # noqa: E402
from src.live_prep.package_crypto import DecryptionError  # noqa: E402
from src.live_prep.package_scopes import open_sealed, scope_key, unwrap_key  # noqa: E402
from src.live_prep.package_sealing import ScopedSealer  # noqa: E402
from src.market.access import read_clubs, reader_keys  # noqa: E402
from src.market.contract import validate_talent_manifest  # noqa: E402
from src.market.publish import publish_talent_data  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
MASTER = "the-master-secret-of-talent-for-the-tests"
OTHER_MASTER = "another-master-secret-as-long-as-the-first"
CLUB_A, CLUB_B = "0b6f0c1e-7a55-4c0e-9d53-0d6f1f1f0001", "7d1c2f7a-91b0-4a86-8a0e-5a5f2b2b0002"


@pytest.fixture(scope="module")
def connection():
    """The real leagues, whose rows are computed once: they are 99 % of what a publication costs (the pipelines over mongomock, 5 s each) and nothing here changes a game."""
    real, exported = talent_publish.export_collection, {}

    def export_once(connection, name, **options):
        key = (name, *sorted(options.items()))
        if key not in exported:
            exported[key] = real(connection, name, **options)
        return copy.deepcopy(exported[key])

    patch = pytest.MonkeyPatch()
    patch.setattr(talent_publish, "export_collection", export_once)
    yield vectors.fixture_connection()
    patch.undo()


def publish(connection, out, clubs=(CLUB_A,), master=MASTER, open_access=False):
    return publish_talent_data(connection, out, ScopedSealer(master, open_access=open_access), [vectors.FEB, vectors.FBCYL], vectors.CATALOGUE, clubs=clubs)


def manifest_of(out):
    return json.loads((out / "index.json").read_text(encoding="utf-8"))


def sealed_files(node):
    """Every entry of a sealed file the manifest has, wherever it is."""
    if isinstance(node, dict):
        if "file" in node and "wraps" in node:
            yield node
        for value in node.values():
            yield from sealed_files(value)
    elif isinstance(node, list):
        for value in node:
            yield from sealed_files(value)


def open_all(out, keys):
    """``{name of the file: its document}`` of the whole publication, opened with ``keys`` (``{scope: key}``)."""
    return {e["file"]: json.loads(open_sealed(json.loads((out / e["file"]).read_text(encoding="utf-8")), e["wraps"], keys)) for e in sealed_files(manifest_of(out))}


def read_as(out, reader, master=MASTER):
    """The publication as the reader of a scope sees it: the login gives them the key of THEIR scope and their grant has, wrapped with it, the one the files are sealed for."""
    manifest = manifest_of(out)
    grant = next(g for g in manifest["grants"] if g["scope"] == reader)
    return open_all(out, {manifest["scope"]: unwrap_key(grant, scope_key(master, reader))})


def tree(out):
    return {str(p.relative_to(out)).replace("\\", "/"): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def test_every_club_and_the_project_open_the_whole_publication_each_one_with_its_own_key(connection, tmp_path):
    manifest = publish(connection, tmp_path, clubs=(CLUB_B, CLUB_A))
    validate_talent_manifest(manifest)
    files = [e["file"] for e in sealed_files(manifest)]
    assert len(files) > 30 and {c["league"] for c in manifest["competitions"]} == {"feb", "fbcyl"}
    as_a = read_as(tmp_path, f"club:{CLUB_A}")
    assert sorted(as_a) == sorted(files) and as_a == read_as(tmp_path, f"club:{CLUB_B}") == read_as(tmp_path, "proyecto")
    assert [g["scope"] for g in manifest["grants"]] == ["proyecto", f"club:{CLUB_A}", f"club:{CLUB_B}"], "a fixed order: the same clubs are the same manifest"


def test_nobody_else_opens_it_neither_with_what_is_published_nor_with_the_key_of_another_club(connection, tmp_path):
    manifest = publish(connection, tmp_path)
    assert "open_key" not in manifest and {tuple(w["scope"] for w in e["wraps"]) for e in sealed_files(manifest)} == {(manifest["scope"],)}
    outsider = scope_key(MASTER, f"club:{CLUB_B}")
    assert [g["scope"] for g in manifest["grants"] if unwrap_key(g, outsider)] == []
    entry = manifest["competitions"][0]
    with pytest.raises(DecryptionError):
        open_sealed(json.loads((tmp_path / entry["file"]).read_text(encoding="utf-8")), entry["wraps"], {manifest["scope"]: outsider, f"club:{CLUB_B}": outsider})


def test_a_new_club_is_one_more_grant_no_file_changes(connection, tmp_path):
    first = publish(connection, tmp_path, clubs=(CLUB_A,))
    before = tree(tmp_path)
    second = publish(connection, tmp_path, clubs=(CLUB_A, CLUB_B))
    after = tree(tmp_path)
    assert {k for k in set(before) | set(after) if before.get(k) != after.get(k)} == {"index.json"}
    assert second["grants"][:2] == first["grants"] and read_as(tmp_path, f"club:{CLUB_B}") == read_as(tmp_path, f"club:{CLUB_A}")
    assert len(after["index.json"]) - len(before["index.json"]) < 200, "what a club costs to every visit"


def test_with_the_same_clubs_and_no_new_game_no_byte_changes(connection, tmp_path):
    publish(connection, tmp_path, clubs=(CLUB_A, CLUB_B))
    before = tree(tmp_path)
    publish(connection, tmp_path, clubs=(CLUB_B, CLUB_A))
    assert tree(tmp_path) == before


def test_while_the_beta_is_open_everybody_reads_as_always_and_the_clubs_can_already_use_their_key(connection, tmp_path):
    manifest = publish(connection, tmp_path, open_access=True)
    validate_talent_manifest(manifest)
    assert open_all(tmp_path, {"abierto": scope_key(MASTER, "abierto")}) == read_as(tmp_path, f"club:{CLUB_A}")
    assert manifest["open_key"] and {tuple(w["scope"] for w in e["wraps"]) for e in sealed_files(manifest)} == {("abierto", manifest["scope"])}


@pytest.mark.parametrize("before_1375", [False, True], ids=["the master key was changed", "from before the clubs had a key"])
def test_a_previous_publication_sealed_with_another_master_is_sealed_again_whole(connection, tmp_path, before_1375):
    """The first publication with the key of Talent finds the one of the key of the packages: keeping a file of it would leave a file nobody opens."""
    old = publish(connection, tmp_path, master=OTHER_MASTER, open_access=True)
    if before_1375:
        (tmp_path / "index.json").write_text(json.dumps({k: v for k, v in old.items() if k not in ("scope", "grants")}), encoding="utf-8")
    new = publish(connection, tmp_path, open_access=True)
    assert not {e["file"] for e in sealed_files(old)} & {e["file"] for e in sealed_files(new)}, "another content of bytes is another name (#1393)"
    assert read_as(tmp_path, f"club:{CLUB_A}") and open_all(tmp_path, {"abierto": scope_key(MASTER, "abierto")})
    with pytest.raises(DecryptionError):
        open_all(tmp_path, {"abierto": scope_key(OTHER_MASTER, "abierto"), new["scope"]: scope_key(OTHER_MASTER, new["scope"])})


def test_when_nobody_says_the_clubs_the_ones_that_had_access_keep_it(connection, tmp_path):
    """``decisions/clubs.json`` is not there (it was never exported, or the archive lost it): it is not «no clubs»."""
    first = publish(connection, tmp_path, clubs=(CLUB_A,))
    assert publish(connection, tmp_path, clubs=None) == first
    assert [g["scope"] for g in publish(connection, tmp_path / "new", clubs=None)["grants"]] == ["proyecto"]


def keys_of(manifest):
    """Everything a visitor who kept ``manifest`` has: its open key and, from the grant of any reader, the key of its scope."""
    return {"abierto": scope_key(MASTER, "abierto"), manifest["scope"]: scope_key(MASTER, manifest["scope"])}


def opened_by(out, keys):
    """The files of the publication that ``keys`` open."""
    found = []
    for entry in sealed_files(manifest_of(out)):
        try:
            open_sealed(json.loads((out / entry["file"]).read_text(encoding="utf-8")), entry["wraps"], keys)
            found.append(entry["file"])
        except DecryptionError:
            pass
    return found


def test_closing_seals_everything_again_so_who_kept_the_open_key_reads_nothing_that_is_published_from_then_on(connection, tmp_path):
    """#1376: a file that did not change would keep its key, and the manifest of the day before, with the open key, would still open it."""
    before = publish(connection, tmp_path, open_access=True)
    after = publish(connection, tmp_path)
    assert "open_key" not in after and after["scope"] != before["scope"]
    assert opened_by(tmp_path, keys_of(before)) == []
    assert not {e["file"] for e in sealed_files(before)} & {e["file"] for e in sealed_files(after)}
    assert len(read_as(tmp_path, f"club:{CLUB_A}")) == len(list(sealed_files(after))) == len(list(sealed_files(before)))
    closed = tree(tmp_path)
    publish(connection, tmp_path)
    assert tree(tmp_path) == closed, "it is sealed again once, not on every run"


def test_a_club_that_leaves_reads_nothing_that_is_published_from_then_on_and_the_others_keep_reading(connection, tmp_path):
    before = publish(connection, tmp_path, clubs=(CLUB_A, CLUB_B))
    after = publish(connection, tmp_path, clubs=(CLUB_A,))
    assert [g["scope"] for g in after["grants"]] == ["proyecto", f"club:{CLUB_A}"]
    assert opened_by(tmp_path, keys_of(before)) == [] and read_as(tmp_path, f"club:{CLUB_A}") == read_as(tmp_path, "proyecto")


def test_while_it_is_open_a_club_that_leaves_seals_nothing_again_but_closing_afterwards_does(connection, tmp_path):
    first = publish(connection, tmp_path, clubs=(CLUB_A, CLUB_B), open_access=True)
    second = publish(connection, tmp_path, clubs=(CLUB_A,), open_access=True)
    assert second["scope"] == first["scope"] and [e["file"] for e in sealed_files(second)] == [e["file"] for e in sealed_files(first)]
    publish(connection, tmp_path, clubs=(CLUB_A,))
    assert opened_by(tmp_path, keys_of(first)) == []


def test_it_can_be_opened_again_and_the_clubs_do_not_notice(connection, tmp_path):
    publish(connection, tmp_path)
    again = publish(connection, tmp_path, open_access=True)
    validate_talent_manifest(again)
    assert open_all(tmp_path, {"abierto": scope_key(MASTER, "abierto")}) == read_as(tmp_path, f"club:{CLUB_A}")


def test_the_studies_read_it_with_the_open_key_and_once_closed_with_the_master_key(connection, tmp_path, monkeypatch):
    """The real reading of ``scripts/equivalence_pilot.py`` (every study starts from it), with the publication in the place of GitHub."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import equivalence_pilot

    monkeypatch.setattr(equivalence_pilot.urllib.request, "urlopen", lambda url, timeout: io.BytesIO((tmp_path / urllib.parse.unquote(url[len(equivalence_pilot.BASE):])).read_bytes()))
    monkeypatch.setattr(equivalence_pilot.time, "sleep", lambda seconds: None)
    monkeypatch.delenv("TALENT_MASTER_KEY", raising=False)
    publish(connection, tmp_path, open_access=True)
    rows, competitions = equivalence_pilot.load_rows()
    assert len(rows) > 30 and len(competitions) == 2
    closed = publish(connection, tmp_path)
    with pytest.raises(ValueError, match="TALENT_MASTER_KEY"):
        equivalence_pilot.load_rows()
    monkeypatch.setenv("TALENT_MASTER_KEY", MASTER)
    assert equivalence_pilot.load_rows()[0] == rows
    assert open_all(tmp_path, reader_keys(closed, {"TALENT_MASTER_KEY": MASTER})) == read_as(tmp_path, "proyecto")


def test_the_clubs_are_read_as_the_export_of_the_staff_writes_them(tmp_path):
    """The golden file is shared with ``frontend/src/server/ops/clubsFile.test.ts``: the action writes it and the publication reads it."""
    (tmp_path / "decisions").mkdir()
    golden = (FIXTURES / "staff_clubs.json").read_text(encoding="utf-8")
    (tmp_path / "decisions" / "clubs.json").write_text(golden, encoding="utf-8")
    assert read_clubs(tmp_path) == [CLUB_A, CLUB_B]
    (tmp_path / "decisions" / "clubs.json").write_text('{"format": 1, "clubs": []}', encoding="utf-8")
    assert read_clubs(tmp_path) == []                                        # nobody has access: it was said, unlike a file that is not there
    assert read_clubs(tmp_path / "nowhere") is None and read_clubs(None) is None


@pytest.mark.parametrize("text", ["", "{not json", "[]", '{"format": 2, "clubs": []}', '{"format": 1}', '{"format": 1, "clubs": "a"}', '{"format": 1, "clubs": [7]}', '{"format": 1, "clubs": [""]}',
                                  '{"format": 1, "clubs": ["a b"]}'])
def test_a_file_of_clubs_that_is_not_one_fails_instead_of_leaving_the_clubs_out(tmp_path, text):
    (tmp_path / "decisions").mkdir()
    (tmp_path / "decisions" / "clubs.json").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        read_clubs(tmp_path)


class TestTheEntryPoint:
    """``run_talent_data.py``: Talent has its own master key (decision of 23/12/2026); the store of images, shared with Analytics, keeps the one of the packages."""

    PACKAGES = "the-master-secret-of-the-packages"

    @pytest.fixture()
    def run(self, connection, tmp_path, monkeypatch):
        import run_talent_data
        import src.database.shared_handler as shared

        handler = type("Handler", (), {"connection": connection})()
        monkeypatch.setattr(shared, "shared_handler", lambda: handler)
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        monkeypatch.setenv("PACKAGE_MASTER_KEY", self.PACKAGES)
        monkeypatch.setenv("TALENT_MASTER_KEY", MASTER)
        return lambda *more: run_talent_data.main(["--out", str(tmp_path / "out"), "--collection", vectors.FEB, *more])

    def test_it_seals_with_the_master_of_talent_for_the_clubs_of_the_archive(self, run, tmp_path, monkeypatch):
        monkeypatch.setenv("TALENT_MASTER_KEY", f" {MASTER}\n")               # as it may come out of a copy and paste
        ext = tmp_path / "ext"
        (ext / "decisions").mkdir(parents=True)
        (ext / "decisions" / "clubs.json").write_text(json.dumps({"format": 1, "clubs": [CLUB_B]}), encoding="utf-8")
        assert run("--ext", str(ext)) == 0
        assert read_as(tmp_path / "out", f"club:{CLUB_B}") and [g["scope"] for g in manifest_of(tmp_path / "out")["grants"]] == ["proyecto", f"club:{CLUB_B}"]

    @pytest.mark.parametrize("value", [None, "", "short"])
    def test_without_the_master_of_talent_it_fails_and_publishes_nothing(self, run, tmp_path, monkeypatch, capsys, value):
        monkeypatch.delenv("TALENT_MASTER_KEY") if value is None else monkeypatch.setenv("TALENT_MASTER_KEY", value)
        assert run() == 2 and "TALENT_MASTER_KEY" in capsys.readouterr().err and not (tmp_path / "out" / "index.json").exists()

    def test_a_broken_file_of_clubs_stops_it(self, run, tmp_path, capsys):
        (tmp_path / "ext" / "decisions").mkdir(parents=True)
        (tmp_path / "ext" / "decisions" / "clubs.json").write_text("[]", encoding="utf-8")
        assert run("--ext", str(tmp_path / "ext")) == 2 and "clubs.json" in capsys.readouterr().err and not (tmp_path / "out" / "index.json").exists()

    def test_an_image_that_analytics_publishes_too_is_the_same_file_of_the_store_because_its_key_is_the_one_of_the_packages(self, run, tmp_path, monkeypatch):
        """A FEB player linked to one of FIBA (the real game of ``tests/fixtures/fiba``) gets her photo of there (#1274); only the network is not real."""
        import requests
        from PIL import Image

        from src.external.fiba_canonical import to_canonical
        from src.external.fiba_page import parse_game
        from src.local_data.media_store import MediaStore, open_media
        from src.market.persons_publish import shard_of

        photo = io.BytesIO()
        Image.new("RGB", (60, 80), "navy").save(photo, "JPEG")
        answer = type("Answer", (), {"content": photo.getvalue(), "status_code": 200, "headers": {"content-length": str(len(photo.getvalue()))}, "raise_for_status": lambda self: None})
        for method in ("get", "head"):
            monkeypatch.setattr(requests, method, lambda url, **options: answer())
        person, ext, media = "feb:10100", tmp_path / "ext", tmp_path / "media"
        for folder in ("links", "fiba"):
            (ext / folder).mkdir(parents=True)
        (ext / "links" / "fiba.json").write_text(json.dumps({"links": [{"external": "fiba:197334", "feb": person, "status": "linked"}]}), encoding="utf-8")
        game = to_canonical(parse_game(gzip.decompress((FIXTURES / "fiba" / "123004.flight.gz").read_bytes()).decode("utf-8")))
        (ext / "fiba" / "2025.jsonl.gz").write_bytes(gzip.compress(json.dumps(game).encode("utf-8")))

        assert run("--ext", str(ext), "--media", str(media)) == 0
        shard = manifest_of(tmp_path / "out")["photos"]["files"][shard_of(person)]["file"]
        mine = read_as(tmp_path / "out", "proyecto")[shard]["photos"][person]
        image = open_media((media / mine["media"]).read_bytes(), mine["key"])
        ref = {k: mine[k] for k in ("media", "key", "type", "sha")}
        assert MediaStore(media, self.PACKAGES, "web-data").put(image, "jpeg") == ref and len(list((media / "m").iterdir())) == 1
        assert MediaStore(tmp_path / "other", MASTER, "talent-data").put(image, "jpeg")["media"] != ref["media"]
