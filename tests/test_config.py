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


def test_gemini_rpm_validation(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_REQUESTS_PER_MINUTE", "x")
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "x.env")
    monkeypatch.setenv("GEMINI_REQUESTS_PER_MINUTE", "0")
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "x.env")


def test_max_images_must_be_positive(monkeypatch, tmp_path):
    monkeypatch.setenv("MAX_IMAGES_PER_ALBUM", "0")
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "x.env")


def test_placeholder_key_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "your-gemini-api-key")
    with pytest.raises(ConfigError):
        load_settings(tmp_path / "x.env").require_gemini_key()


def test_empty_log_file_disables_file_logging(monkeypatch, tmp_path):
    monkeypatch.setenv("LOG_FILE", "")
    assert load_settings(tmp_path / "x.env").log_file is None


def test_setup_logging_writes_to_file(tmp_path):
    import logging

    from photo_buck_babe.logging_setup import setup_logging

    log = tmp_path / "logs" / "a.log"
    setup_logging("INFO", log)
    logging.getLogger("teste").info("olá")
    logging.shutdown()
    assert "olá" in log.read_text(encoding="utf-8")
