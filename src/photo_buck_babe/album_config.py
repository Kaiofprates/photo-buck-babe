"""Configuração do álbum via YAML/JSON (T-040)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields, replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .exceptions import ConfigError
from .pdf_themes import PAGE_SIZES, THEMES, Theme

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}")
COLOR_KEYS = {"bg", "cover_bg", "section_bg", "accent", "text", "muted"}
KNOWN_KEYS = {
    "baby_name",
    "birth_date",
    "folder_id",
    "output",
    "theme",
    "page_size",
    "title",
    "colors",
    "fonts_dir",
    "include_timeline",
    "max_images",
}


def parse_birth_date(value: Any) -> datetime:
    """Aceita YYYY-MM-DD (texto, ou data já interpretada pelo YAML)."""
    try:
        if isinstance(value, datetime):
            d = value.date()
        elif isinstance(value, date):
            d = value
        else:
            d = date.fromisoformat(str(value).strip())
    except ValueError:
        raise ConfigError(f"Data de nascimento inválida: {value!r} (use AAAA-MM-DD)") from None
    if d > datetime.now(timezone.utc).date():
        raise ConfigError(f"Data de nascimento no futuro: {d}")
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


@dataclass(frozen=True)
class AlbumConfig:
    baby_name: str | None = None
    birth_date: datetime | None = None
    folder_id: str | None = None
    output: Path | None = None
    theme: str = "pastel_blue"
    page_size: str = "square_30"
    title: str = "Álbum de memórias"
    colors: dict[str, str] = field(default_factory=dict)
    fonts_dir: Path | None = None
    include_timeline: bool = True
    max_images: int | None = None

    def merged(self, **overrides: Any) -> AlbumConfig:
        """Aplica valores da linha de comando (ignora os None) por cima do arquivo."""
        return replace(self, **{k: v for k, v in overrides.items() if v is not None})

    def resolve_theme(self) -> Theme | str:
        """Tema nomeado, com as cores personalizadas do arquivo por cima, se houver."""
        if not self.colors:
            return self.theme
        return replace(THEMES[self.theme], **self.colors)

    def require(self, *names: str) -> None:
        missing = [n for n in names if not getattr(self, n)]
        if missing:
            raise ConfigError(
                f"Faltando: {', '.join(missing)} (via opção ou arquivo de configuração)"
            )


def validate(cfg: AlbumConfig) -> AlbumConfig:
    if cfg.theme not in THEMES:
        raise ConfigError(f"Tema desconhecido: {cfg.theme!r}. Opções: {', '.join(THEMES)}")
    if cfg.page_size not in PAGE_SIZES:
        raise ConfigError(
            f"Formato desconhecido: {cfg.page_size!r}. Opções: {', '.join(PAGE_SIZES)}"
        )
    for key, val in cfg.colors.items():
        if key not in COLOR_KEYS:
            raise ConfigError(f"Cor desconhecida: {key!r}. Opções: {', '.join(sorted(COLOR_KEYS))}")
        if not isinstance(val, str) or not HEX_RE.fullmatch(val):
            raise ConfigError(f"Cor inválida para {key}: {val!r} (use #RRGGBB)")
    if cfg.max_images is not None and cfg.max_images < 1:
        raise ConfigError("max_images deve ser >= 1")
    return cfg


def load_album_config(path: str | Path | None) -> AlbumConfig:
    if path is None:
        return AlbumConfig()
    p = Path(path)
    if not p.is_file():
        raise ConfigError(f"Arquivo de configuração não encontrado: {p}")
    try:
        text = p.read_text(encoding="utf-8")
        data = json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"Configuração inválida em {p.name}: {exc}") from exc
    data = data or {}
    if not isinstance(data, dict):
        raise ConfigError(f"{p.name}: o conteúdo deve ser um mapa chave: valor")
    unknown = set(data) - KNOWN_KEYS
    if unknown:
        raise ConfigError(f"Chaves desconhecidas em {p.name}: {', '.join(sorted(unknown))}")

    kwargs: dict[str, Any] = {}
    for key in (
        "baby_name",
        "folder_id",
        "theme",
        "page_size",
        "title",
        "include_timeline",
        "max_images",
    ):
        if key in data:
            kwargs[key] = data[key]
    if "birth_date" in data:
        kwargs["birth_date"] = parse_birth_date(data["birth_date"])
    for key in ("output", "fonts_dir"):
        if key in data:
            kwargs[key] = Path(data[key])
    if "colors" in data:
        if not isinstance(data["colors"], dict):
            raise ConfigError("colors deve ser um mapa nome: #RRGGBB")
        kwargs["colors"] = dict(data["colors"])
    allowed = {f.name for f in fields(AlbumConfig)}
    return validate(AlbumConfig(**{k: v for k, v in kwargs.items() if k in allowed}))
