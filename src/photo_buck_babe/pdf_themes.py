"""Temas e formatos de página do PDF (T-028)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .exceptions import ConfigError


@dataclass(frozen=True)
class Theme:
    bg: str  # fundo das páginas de foto (papel off-white quente)
    cover_bg: str
    section_bg: str
    accent: str
    text: str
    muted: str
    surface: str = "#ffffff"  # papel branco de molduras/passe-partout
    gold: str = "#bfa27a"  # filetes e ornamentos editoriais sutis
    heading_font: str = '"EB Garamond", "Playfair Display", "Georgia", "Liberation Serif", serif'
    body_font: str = '"Lato", "Helvetica Neue", "Liberation Sans", sans-serif'
    script_font: str = '"Dancing Script", "EB Garamond", "Georgia", "Liberation Serif", serif'


THEMES: dict[str, Theme] = {
    "pastel_blue": Theme(
        bg="#faf8f5",
        cover_bg="#e3ebf1",
        section_bg="#edf2f6",
        accent="#3d5e78",
        text="#2b3440",
        muted="#748494",
        surface="#ffffff",
        gold="#bfa27a",
    ),
    "pastel_pink": Theme(
        bg="#fbf9f6",
        cover_bg="#f2e3e6",
        section_bg="#f7ecee",
        accent="#8e4f5e",
        text="#3b2d31",
        muted="#8e777d",
        surface="#ffffff",
        gold="#c4a482",
    ),
    "pastel_green": Theme(
        bg="#faf9f5",
        cover_bg="#e2ebe3",
        section_bg="#edf3ee",
        accent="#426551",
        text="#29362e",
        muted="#728579",
        surface="#ffffff",
        gold="#bca276",
    ),
    "cream": Theme(
        bg="#fbf9f4",
        cover_bg="#efe6d7",
        section_bg="#f5efe4",
        accent="#845d33",
        text="#352b20",
        muted="#8a7a66",
        surface="#ffffff",
        gold="#b89559",
    ),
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

MONTHS_SHORT_PT = [
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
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


def format_short_date_pt(dt: datetime) -> str:
    return f"{dt.day:02d} {MONTHS_SHORT_PT[dt.month - 1]} {dt.year}"


def format_month_year_pt(dt: datetime) -> str:
    return f"{MONTHS_PT[dt.month - 1].capitalize()} de {dt.year}"
