import pytest

from photo_buck_babe.config import load_settings
from photo_buck_babe.exceptions import ConfigError, PhotoBuckError


def test_defaults(monkeypatch, tmp_path):
    for var in ("MAX_IMAGES_PER_ALBUM", "GEMINI_API_KEY", "DEFAULT_THEME"):
        monkeypatch.delenv(var, raising=False)
    s = load_settings(tmp_path / "nao-existe.env")
    assert s.max_images_per_album == 100
    assert s.default_theme == "pastel_blue"


def test_invalid_max_images(monkeypatch, tmp_path):
    monkeypatch.setenv("MAX_IMAGES_PER_ALBUM", "abc")
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "x.env")


def test_require_gemini_key(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "x.env").require_gemini_key()


def test_hierarchy():
    assert issubclass(ConfigError, PhotoBuckError)
