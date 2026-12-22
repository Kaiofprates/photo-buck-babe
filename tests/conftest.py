"""Fixtures compartilhadas: Drive e Gemini falsos, sem rede."""

import random
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from photo_buck_babe.drive_connector import DriveFile
from photo_buck_babe.exceptions import GeminiError, GoogleDriveError


def _noise(path, seed, size=(48, 36)):
    rnd = random.Random(seed)
    im = Image.new("L", size)
    im.putdata([rnd.randrange(0, 200) for _ in range(size[0] * size[1])])
    im.convert("RGB").save(path, "JPEG")


class FakeConnector:
    """Quarenta fotos espalhadas por 6 meses; datas só no 'modifiedTime' do Drive."""

    def __init__(self, n=40, fail_download=(), start=datetime(2023, 1, 12, tzinfo=timezone.utc)):
        self.files = [
            DriveFile(
                id=f"f{i:03d}",
                name=f"foto{i}.jpg",
                mime_type="image/jpeg",
                md5=f"m{i}",
                modified_time=(start + timedelta(days=i * 5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
            for i in range(n)
        ]
        self.fail_download = set(fail_download)
        self.downloads = 0

    def list_images(self, folder_id):
        if folder_id == "vazia":
            return []
        return list(self.files)

    def download_file(self, file, dest_dir, *, force=False):
        if file.id in self.fail_download:
            raise GoogleDriveError("boom")
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / f"{file.id}.jpg"
        if force or not path.exists():
            self.downloads += 1
            _noise(path, int(file.id[1:]))
        return path

    def download_folder(self, folder_id, dest, *, force=False):
        return [str(self.download_file(f, dest, force=force)) for f in self.list_images(folder_id)]


class FakeAnalyzer:
    def __init__(self, fail_all=False, fail_ids=()):
        self.calls = 0
        self.fail_all = fail_all
        self.fail_paths = set(fail_ids)

    def analyze_image(self, path):
        self.calls += 1
        if self.fail_all or any(x in str(path) for x in self.fail_paths):
            raise GeminiError("sem quota")
        n = int(str(path).split("f")[-1].split(".")[0])
        return {
            "caption": f"Legenda {n}",
            "milestone": "primeiro sorriso" if n == 20 else None,
            "quality": 5 + n % 5,
            "description": "",
            "context": "",
            "estimated_age_months": None,
        }

    def generate_section_intro(self, period, highlights, baby_name="o bebê"):
        return f"{baby_name}: {period}"


@pytest.fixture
def connector():
    return FakeConnector()


@pytest.fixture
def analyzer():
    return FakeAnalyzer()
