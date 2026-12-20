"""Carregamento de configuração a partir de variáveis de ambiente / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .exceptions import ConfigError


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str | None
    drive_credentials_path: Path
    drive_token_path: Path
    gemini_vision_model: str
    gemini_text_model: str
    gemini_requests_per_minute: int
    default_theme: str
    max_images_per_album: int
    cache_dir: Path
    log_level: str
    log_file: Path | None

    def require_gemini_key(self) -> str:
        if not self.gemini_api_key or self.gemini_api_key == "your-gemini-api-key":
            raise ConfigError("GEMINI_API_KEY não configurada. Veja .env.example.")
        return self.gemini_api_key


def load_settings(env_file: str | os.PathLike | None = None) -> Settings:
    """Lê o .env (se existir) e devolve as configurações tipadas."""
    load_dotenv(env_file, override=False)
    try:
        max_images = int(os.getenv("MAX_IMAGES_PER_ALBUM", "100"))
    except ValueError as exc:
        raise ConfigError("MAX_IMAGES_PER_ALBUM deve ser um inteiro.") from exc
    if max_images < 1:
        raise ConfigError("MAX_IMAGES_PER_ALBUM deve ser >= 1.")

    try:
        rpm = int(os.getenv("GEMINI_REQUESTS_PER_MINUTE", "30"))
    except ValueError as exc:
        raise ConfigError("GEMINI_REQUESTS_PER_MINUTE deve ser um inteiro.") from exc
    if rpm < 1:
        raise ConfigError("GEMINI_REQUESTS_PER_MINUTE deve ser >= 1.")

    log_file = os.getenv("LOG_FILE", "logs/photo_buck_babe.log")
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        drive_credentials_path=Path(os.getenv("GOOGLE_DRIVE_CREDENTIALS_PATH", "credentials.json")),
        drive_token_path=Path(os.getenv("GOOGLE_DRIVE_TOKEN_PATH", "token.json")),
        gemini_vision_model=os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash"),
        gemini_text_model=os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash"),
        gemini_requests_per_minute=rpm,
        default_theme=os.getenv("DEFAULT_THEME", "pastel_blue"),
        max_images_per_album=max_images,
        cache_dir=Path(os.getenv("CACHE_DIR", "cache")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        log_file=Path(log_file) if log_file else None,
    )
