import hashlib
from types import SimpleNamespace

import pytest
from googleapiclient.errors import HttpError

from photo_buck_babe import drive_connector as dc
from photo_buck_babe.drive_connector import DriveConnector, DriveFile
from photo_buck_babe.exceptions import GoogleDriveError

CONTENT = b"fake-jpeg-bytes"
MD5 = hashlib.md5(CONTENT).hexdigest()


def http_error(status):
    return HttpError(SimpleNamespace(status=status, reason="x"), b"{}")


class FakeRequest:
    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class FakeFiles:
    def __init__(self, pages, fail_list=None):
        self.pages = pages
        self.list_calls = []
        self.fail_list = list(fail_list or [])

    def list(self, **kwargs):
        self.list_calls.append(kwargs)

        def run():
            if self.fail_list:
                raise http_error(self.fail_list.pop(0))
            return self.pages[kwargs.get("pageToken") or "first"]

        return FakeRequest(run)

    def get_media(self, **kwargs):
        return kwargs


class FakeService:
    def __init__(self, pages, **kw):
        self._files = FakeFiles(pages, **kw)

    def files(self):
        return self._files


class FakeDownloader:
    fail_times = 0
    calls = 0

    def __init__(self, fh, request):
        self.fh = fh

    def next_chunk(self):
        FakeDownloader.calls += 1
        if FakeDownloader.fail_times > 0:
            FakeDownloader.fail_times -= 1
            raise http_error(503)
        self.fh.write(CONTENT)
        return None, True


@pytest.fixture(autouse=True)
def fake_downloader(monkeypatch):
    FakeDownloader.fail_times = 0
    FakeDownloader.calls = 0
    monkeypatch.setattr(dc, "MediaIoBaseDownload", FakeDownloader)


def raw(id_, name, mime="image/jpeg", md5=MD5):
    return {
        "id": id_,
        "name": name,
        "mimeType": mime,
        "size": str(len(CONTENT)),
        "md5Checksum": md5,
    }


def connector(pages, **kw):
    return DriveConnector(FakeService(pages), sleep=lambda s: None, **kw)


def test_list_paginates_and_filters_unsupported():
    pages = {
        "first": {
            "files": [raw("a", "1.jpg"), raw("b", "2.gif", "image/gif")],
            "nextPageToken": "t2",
        },
        "t2": {"files": [raw("c", "3.png", "image/png")]},
    }
    c = connector(pages)
    files = c.list_images("folder123")
    assert [f.id for f in files] == ["a", "c"]
    assert len(c._service.files().list_calls) == 2
    assert "mimeType contains 'image/'" in c._service.files().list_calls[0]["q"]


def test_list_rejects_malicious_folder_id():
    with pytest.raises(GoogleDriveError):
        connector({}).list_images("x' or name contains 'y")


def test_list_retries_then_succeeds():
    svc = FakeService({"first": {"files": []}}, fail_list=[429, 503])
    assert DriveConnector(svc, sleep=lambda s: None).list_images("f") == []


def test_list_does_not_retry_403():
    svc = FakeService({"first": {"files": []}}, fail_list=[403])
    with pytest.raises(GoogleDriveError):
        DriveConnector(svc, sleep=lambda s: None).list_images("f")


def test_download_and_cache(tmp_path):
    c = connector({})
    f = DriveFile.from_api(raw("a", "foto bebê.jpg"))
    p = c.download_file(f, tmp_path)
    assert p.read_bytes() == CONTENT and p.name.startswith("a_")
    assert not list(tmp_path.glob("*.part"))
    calls = FakeDownloader.calls
    c.download_file(f, tmp_path)  # cache hit
    assert FakeDownloader.calls == calls
    c.download_file(f, tmp_path, force=True)  # força
    assert FakeDownloader.calls == calls + 1


def test_download_retries_transient_failure(tmp_path):
    FakeDownloader.fail_times = 2
    f = DriveFile.from_api(raw("a", "x.jpg"))
    assert connector({}).download_file(f, tmp_path).exists()


def test_download_checksum_mismatch_leaves_no_file(tmp_path):
    f = DriveFile.from_api(raw("a", "x.jpg", md5="0" * 32))
    with pytest.raises(GoogleDriveError):
        connector({}).download_file(f, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_download_folder_skips_failures(tmp_path):
    pages = {"first": {"files": [raw("a", "1.jpg"), raw("b", "2.jpg", md5="0" * 32)]}}
    paths = connector(pages).download_folder("f", tmp_path)
    assert len(paths) == 1


def test_heic_converted_to_jpg(tmp_path, monkeypatch):
    def fake_convert(src, dst, quality=92):
        assert src.exists()
        dst.write_bytes(b"jpg")

    monkeypatch.setattr(dc, "convert_heic_to_jpg", fake_convert)
    f = DriveFile.from_api(raw("h", "IMG_1.HEIC", "image/heic"))
    p = connector({}).download_file(f, tmp_path)
    assert p.suffix == ".jpg" and p.read_bytes() == b"jpg"
    assert [x.name for x in tmp_path.iterdir()] == [p.name]  # original removido


def test_real_heic_conversion_keeps_image(tmp_path):
    pytest.importorskip("pillow_heif")
    from PIL import Image
    from pillow_heif import register_heif_opener

    register_heif_opener()
    src, dst = tmp_path / "a.heic", tmp_path / "a.jpg"
    Image.new("RGB", (64, 48), (200, 100, 50)).save(src)
    dc.convert_heic_to_jpg(src, dst)
    with Image.open(dst) as im:
        assert im.format == "JPEG" and im.size == (64, 48)


def test_corrupt_heic_raises_and_leaves_no_output(tmp_path):
    src, dst = tmp_path / "a.heic", tmp_path / "a.jpg"
    src.write_bytes(b"lixo")
    with pytest.raises(GoogleDriveError):
        dc.convert_heic_to_jpg(src, dst)
    assert not dst.exists()


def test_network_errors_are_retried_then_reported(tmp_path):
    calls = []

    class Flaky:
        def files(self):
            return self

        def list(self, **kw):
            def run():
                calls.append(1)
                raise TimeoutError("sem rede")

            return FakeRequest(run)

    c = DriveConnector(Flaky(), max_retries=2, sleep=lambda s: None)
    with pytest.raises(GoogleDriveError, match="sem rede"):
        c.list_images("pasta")
    assert len(calls) == 3


def test_from_settings_builds_service(monkeypatch):
    from photo_buck_babe.config import load_settings

    monkeypatch.setattr(dc, "get_credentials", lambda a, b: "creds")
    seen = {}
    monkeypatch.setattr(
        dc, "build", lambda *a, **kw: seen.update(args=a, kw=kw) or SimpleNamespace()
    )
    assert isinstance(DriveConnector.from_settings(load_settings("nao-existe.env")), DriveConnector)
    assert seen["args"] == ("drive", "v3") and seen["kw"]["credentials"] == "creds"
