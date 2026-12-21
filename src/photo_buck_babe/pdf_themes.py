"""Temas e formatos de página do PDF (T-028)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .exceptions import ConfigError


@dataclass(frozen=True)
class Theme:
    bg: str  # fundo das páginas de foto
    cover_bg: str
    section_bg: str
    accent: str
    text: str
    muted: str
    heading_font: str = '"Playfair Display", "Georgia", "DejaVu Serif", serif'
    body_font: str = '"Lato", "Helvetica Neue", "DejaVu Sans", sans-serif'


THEMES: dict[str, Theme] = {
    "pastel_blue": Theme("#fbfdff", "#dbeafe", "#bfdbfe", "#3b6ea5", "#243447", "#6b7f95"),
    "pastel_pink": Theme("#fffafc", "#fce7f3", "#fbcfe8", "#b5547f", "#432a35", "#8a6b78"),
    "pastel_green": Theme("#fbfefb", "#dcfce7", "#bbf7d0", "#3f7d58", "#243a2c", "#6b8a76"),
    "cream": Theme("#fffdf8", "#fef3c7", "#fde68a", "#a16207", "#3b2f1a", "#8a7a5c"),
}

# Tamanhos em mm (largura, altura).
PAGE_SIZES: dict[str, tuple[int, int]] = {
    "a4": (210, 297),
    "a4_landscape": (297, 210),
    "square_30": (300, 300),
    "square_21": (210, 210),
}

MONTHS_PT = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]


def get_theme(name: str) -> Theme:
    try:
        return THEMES[name]
    except KeyError:
        raise ConfigError(f"Tema desconhecido: {name!r}. Opções: {', '.join(THEMES)}") from None


def get_page_size(name: str) -> tuple[int, int]:
    try:
        return PAGE_SIZES[name]
    except KeyError:
        raise ConfigError(
            f"Formato desconhecido: {name!r}. Opções: {', '.join(PAGE_SIZES)}"
        ) from None


def format_date_pt(dt: datetime) -> str:
    return f"{dt.day} de {MONTHS_PT[dt.month - 1]} de {dt.year}"
