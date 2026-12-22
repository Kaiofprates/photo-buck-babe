"""Gerador do PDF do álbum via HTML/CSS + WeasyPrint (Épico 6 — Estilo Fotolivro Boutique)."""

from __future__ import annotations

import html
import logging
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .dates import age_label
from .exceptions import PDFGenerationError
from .models import AlbumModel, AlbumSection, AnalyzedImage, PageLayout
from .pdf_themes import (
    Theme,
    format_date_pt,
    format_month_year_pt,
    format_short_date_pt,
    get_page_size,
    get_theme,
)

logger = logging.getLogger(__name__)

MAX_EMBED_SIDE = 1600  # SDD 10: reduz as fotos antes de embutir
TIMELINE_ENTRIES_PER_PAGE = 5
BACK_COVER_QUOTE = "Os dias passam devagar, mas os anos voam. Guarde cada instante."


def esc(text: object) -> str:
    """Todo texto vindo do usuário ou da IA passa por aqui antes de entrar no HTML."""
    return html.escape(str(text or ""), quote=True)


# ---- ornamentos SVG vetoriais ----------------------------------------------
def _svg_botanical(color: str, width_mm: float = 28.0) -> str:
    """Raminho botânico delicado e simétrico para capa, carta e capítulos."""
    h = round(width_mm * 24 / 140, 2)
    c = esc(color)
    return (
        f'<svg class="ornament" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 140 24" width="{width_mm}mm" height="{h}mm">'
        f'<path d="M62 12 C48 12, 34 13, 14 12" fill="none" stroke="{c}" '
        f'stroke-width="0.9" stroke-linecap="round"/>'
        f'<path d="M78 12 C92 12, 106 13, 126 12" fill="none" stroke="{c}" '
        f'stroke-width="0.9" stroke-linecap="round"/>'
        # folhas esquerda
        f'<path d="M52 12 C48 6, 40 5, 37 10 C42 12, 48 12, 52 12 Z" '
        f'fill="{c}" fill-opacity="0.18" stroke="{c}" stroke-width="0.8"/>'
        f'<path d="M44 12 C40 18, 32 19, 29 14 C34 12, 40 12, 44 12 Z" '
        f'fill="{c}" fill-opacity="0.18" stroke="{c}" stroke-width="0.8"/>'
        f'<path d="M29 12 C25 7, 19 7, 16 11 C21 12, 25 12, 29 12 Z" '
        f'fill="{c}" fill-opacity="0.18" stroke="{c}" stroke-width="0.8"/>'
        # folhas direita
        f'<path d="M88 12 C92 6, 100 5, 103 10 C98 12, 92 12, 88 12 Z" '
        f'fill="{c}" fill-opacity="0.18" stroke="{c}" stroke-width="0.8"/>'
        f'<path d="M96 12 C100 18, 108 19, 111 14 C106 12, 100 12, 96 12 Z" '
        f'fill="{c}" fill-opacity="0.18" stroke="{c}" stroke-width="0.8"/>'
        f'<path d="M111 12 C115 7, 121 7, 124 11 C119 12, 115 12, 111 12 Z" '
        f'fill="{c}" fill-opacity="0.18" stroke="{c}" stroke-width="0.8"/>'
        # estrela central 4 pontas
        f'<path d="M70 5 L71.6 10.4 L77 12 L71.6 13.6 L70 19 L68.4 13.6 L63 12 L68.4 10.4 Z" '
        f'fill="{c}" fill-opacity="0.85"/>'
        "</svg>"
    )


def _svg_rule(color: str, width_mm: float = 42.0) -> str:
    """Filete editorial fino com losango central."""
    h = round(width_mm * 10 / 180, 2)
    c = esc(color)
    return (
        f'<svg class="ornament-rule" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 180 10" width="{width_mm}mm" height="{h}mm">'
        f'<line x1="0" y1="5" x2="78" y2="5" stroke="{c}" '
        'stroke-width="0.8" stroke-opacity="0.65"/>'
        f'<line x1="102" y1="5" x2="180" y2="5" stroke="{c}" '
        'stroke-width="0.8" stroke-opacity="0.65"/>'
        f'<path d="M90 1 L93 5 L90 9 L87 5 Z" fill="{c}" fill-opacity="0.85"/>'
        f'<circle cx="82" cy="5" r="1.1" fill="{c}" fill-opacity="0.55"/>'
        f'<circle cx="98" cy="5" r="1.1" fill="{c}" fill-opacity="0.55"/>'
        "</svg>"
    )


def _svg_star(color: str, size_mm: float = 2.6) -> str:
    c = esc(color)
    return (
        f'<svg class="star-icon" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 12 12" width="{size_mm}mm" height="{size_mm}mm">'
        f'<path d="M6 0.5 L7.3 4.7 L11.5 6 L7.3 7.3 L6 11.5 L4.7 7.3 L0.5 6 L4.7 4.7 Z" '
        f'fill="{c}"/>'
        "</svg>"
    )


# ---- imagens ---------------------------------------------------------------
class ImageStore:
    """Redimensiona cada foto uma única vez e devolve a URI do arquivo reduzido."""

    def __init__(self, workdir: Path) -> None:
        self._dir = workdir
        self._cache: dict[str, tuple[str, int, int] | None] = {}

    def get(self, img: AnalyzedImage) -> tuple[str, int, int] | None:
        if img.file_path not in self._cache:
            self._cache[img.file_path] = self._prepare(img.file_path)
        return self._cache[img.file_path]

    def _prepare(self, path: str) -> tuple[str, int, int] | None:
        try:
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((MAX_EMBED_SIDE, MAX_EMBED_SIDE))
                out = self._dir / f"img_{len(self._cache):05d}.jpg"
                im.save(out, "JPEG", quality=90)
                return out.as_uri(), im.width, im.height
        except (OSError, UnidentifiedImageError) as exc:
            logger.warning("Foto ignorada no PDF (%s): %s", path, exc)
            return None


def _fonts_css(fonts_dir: Path | None) -> str:
    """@font-face para cada .ttf/.otf da pasta; o nome da família é o nome do arquivo."""
    if not fonts_dir or not fonts_dir.is_dir():
        return ""
    rules = []
    for f in sorted(fonts_dir.iterdir()):
        if f.suffix.lower() in {".ttf", ".otf"}:
            rules.append(
                f'@font-face {{ font-family: "{f.stem}"; src: url("{f.resolve().as_uri()}"); }}'
            )
    return "\n".join(rules)


def _scale_pt(css: str, factor: float) -> str:
    """Escala todos os tamanhos em pt (as fontes foram desenhadas para base 210mm)."""
    return re.sub(r"(\d+(?:\.\d+)?)pt", lambda m: f"{float(m[1]) * factor:.1f}pt", css)


def _page_metrics(width: int, height: int) -> tuple[int, float]:
    """Retorna (margem_mm, fator_escala) para o formato da página."""
    m = round(min(width, height) * 0.065)
    scale = max(1.0, min(width, height) / 210)
    return m, scale


def build_css(theme: Theme, width: int, height: int, fonts_dir: Path | None = None) -> str:
    m, scale = _page_metrics(width, height)
    inset_outer = round(m * 0.48, 1)
    inset_inner = round(inset_outer + 1.8 * scale, 1)
    card_pad = round(2.5 * scale, 1)
    card_pad_b = round(3.0 * scale, 1)
    gap = round(4.8 * scale, 1)
    tl_date_w = round(46.0 * scale, 1)
    tl_axis_w = round(8.0 * scale, 1)
    tl_thumb = round(20.0 * scale, 1)
    tl_dot = round(3.6 * scale, 1)
    tl_card_pad = round(2.8 * scale, 1)
    tl_item_pad = round(3.4 * scale, 1)
    is_short = height <= 215
    cover_mat_w = "74%" if is_short else ("82%" if width >= height else "88%")
    cover_pad_v = round((m * 0.9) if is_short else (m * 1.15), 1)
    return _scale_pt(
        f"""
{_fonts_css(fonts_dir)}
@page {{ size: {width}mm {height}mm; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{
    margin: 0;
    font-family: {theme.body_font};
    color: {theme.text};
    -webkit-font-smoothing: antialiased;
}}
.page {{
    width: {width}mm;
    height: {height}mm;
    padding: {m}mm;
    overflow: hidden;
    page-break-after: always;
    background: {theme.bg};
    position: relative;
    display: flex;
    flex-direction: column;
}}
.page:last-child {{ page-break-after: auto; }}
h1, h2, h3 {{ font-family: {theme.heading_font}; font-weight: 400; margin: 0; }}
.ornament, .ornament-rule, .star-icon {{ display: block; flex-shrink: 0; }}
.ornament {{ margin: 0 auto; }}
.ornament-rule {{ margin: {round(3.5 * scale, 1)}mm auto; }}

/* moldura dupla de livro de arte (capa, separadores, contracapa) */
.archival-border {{
    position: absolute;
    top: {inset_outer}mm; right: {inset_outer}mm;
    bottom: {inset_outer}mm; left: {inset_outer}mm;
    border: 0.35mm solid {theme.gold};
    opacity: 0.65;
    pointer-events: none;
}}
.archival-border-inner {{
    position: absolute;
    top: {inset_inner}mm; right: {inset_inner}mm;
    bottom: {inset_inner}mm; left: {inset_inner}mm;
    border: 0.2mm solid {theme.accent};
    opacity: 0.22;
    pointer-events: none;
}}

/* cabeçalho e rodapé editoriais */
.page-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    padding-bottom: {round(2.2 * scale, 1)}mm;
    margin-bottom: {round(4.0 * scale, 1)}mm;
    border-bottom: 0.2mm solid {theme.gold};
    flex-shrink: 0;
}}
.page-header .hdr-baby {{
    font-size: 7.5pt;
    letter-spacing: 0.24em;
    text-transform: uppercase;
    color: {theme.accent};
}}
.page-header .hdr-sec {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 9pt;
    color: {theme.muted};
}}
.page-footer {{
    margin-top: {round(3.0 * scale, 1)}mm;
    text-align: center;
    font-family: {theme.heading_font};
    font-size: 8.5pt;
    letter-spacing: 0.16em;
    color: {theme.muted};
    flex-shrink: 0;
}}

/* capa */
.cover {{
    background: linear-gradient(
        165deg, {theme.cover_bg} 0%, {theme.section_bg} 55%, {theme.cover_bg} 100%
    );
    padding: {cover_pad_v}mm {round(m * 1.15, 1)}mm;
    align-items: center;
    text-align: center;
}}
.cover-top {{
    flex-shrink: 0;
    margin-bottom: {round((3.0 if is_short else 5.0) * scale, 1)}mm;
}}
.cover .sub {{
    font-size: 8pt;
    color: {theme.muted};
    letter-spacing: 0.28em;
    text-transform: uppercase;
    margin-top: {round(2.2 * scale, 1)}mm;
}}
.cover h1 {{
    font-size: {36 if is_short else 44}pt;
    color: {theme.accent};
    letter-spacing: 0.04em;
    line-height: 1.08;
    margin-top: {round(1.0 * scale, 1)}mm;
}}
.cover-mat {{
    width: {cover_mat_w};
    flex: 1;
    min-height: 0;
    background: {theme.surface};
    padding: {round(3.2 * scale, 1)}mm;
    box-shadow: 0 {round(1.6 * scale, 1)}mm {round(4.0 * scale, 1)}mm rgba(30, 35, 45, 0.11);
    border: 0.25mm solid rgba(30, 35, 45, 0.08);
    display: flex;
}}
.cover-mat .frame {{
    flex: 1;
    min-height: 0;
    min-width: 0;
    overflow: hidden;
    border-radius: 0.5mm;
    background: {theme.section_bg};
}}
.cover-bottom {{
    flex-shrink: 0;
    margin-top: {round((2.5 if is_short else 4.0) * scale, 1)}mm;
}}
.cover .date {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 13pt;
    color: {theme.text};
    letter-spacing: 0.04em;
}}

/* carta de abertura */
.centered {{ justify-content: center; align-items: center; text-align: center; }}
.letter {{ background: {theme.bg}; }}
.letter-card {{
    width: 82%;
    max-height: 82%;
    padding: {round(11 * scale, 1)}mm {round(13 * scale, 1)}mm;
    background: {theme.surface};
    border: 0.3mm solid {theme.gold};
    box-shadow: 0 {round(1.4 * scale, 1)}mm {round(3.8 * scale, 1)}mm rgba(30, 35, 45, 0.06);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
}}
.letter h2 {{
    font-family: {theme.script_font};
    font-size: 32pt;
    color: {theme.accent};
    margin-top: {round(3.5 * scale, 1)}mm;
    line-height: 1.15;
}}
.letter p {{
    font-family: {theme.heading_font};
    font-size: 13.5pt;
    line-height: 1.8;
    color: {theme.text};
    max-width: 92%;
    margin: {round(2.5 * scale, 1)}mm 0;
}}
.letter-sign {{
    margin-top: {round(4 * scale, 1)}mm;
    display: flex;
    align-items: center;
    justify-content: center;
}}

/* separadores de seção / capítulo */
.divider {{
    background: linear-gradient(155deg, {theme.section_bg} 0%, {theme.bg} 100%);
}}
.divider-inner {{
    max-width: 74%;
    display: flex;
    flex-direction: column;
    align-items: center;
}}
.divider .chapter-num {{
    font-size: 8pt;
    letter-spacing: 0.28em;
    text-transform: uppercase;
    color: {theme.muted};
    margin-bottom: {round(3.2 * scale, 1)}mm;
}}
.divider h2 {{
    font-size: 36pt;
    color: {theme.accent};
    letter-spacing: 0.03em;
    margin-top: {round(3.2 * scale, 1)}mm;
    line-height: 1.15;
}}
.divider p {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 14pt;
    line-height: 1.75;
    color: {theme.text};
    margin: {round(1.5 * scale, 1)}mm 0 0;
}}
.divider .date-span {{
    margin-top: {round(6 * scale, 1)}mm;
    font-size: 8pt;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: {theme.muted};
    padding: {round(1.2 * scale, 1)}mm {round(4 * scale, 1)}mm;
    border-top: 0.2mm solid {theme.gold};
    border-bottom: 0.2mm solid {theme.gold};
}}

/* frames e cartões de foto */
.frame {{ flex: 1; min-height: 0; min-width: 0; overflow: hidden; }}
.frame img {{ width: 100%; height: 100%; display: block; }}
.cover-fit img {{ object-fit: cover; object-position: center 25%; }}
.contain img {{ object-fit: contain; }}

/* página hero (passe-partout exato, sem barras cinzas) */
.hero-stage {{
    flex: 1;
    min-height: 0;
    display: flex;
    align-items: center;
    justify-content: center;
}}
.hero-mat {{
    background: {theme.surface};
    padding: {round(3.0 * scale, 1)}mm;
    box-shadow: 0 {round(1.5 * scale, 1)}mm {round(3.8 * scale, 1)}mm rgba(30, 35, 45, 0.10);
    border: 0.25mm solid rgba(30, 35, 45, 0.07);
    border-radius: 0.8mm;
    display: flex;
}}
.hero-mat img {{
    width: 100%;
    height: 100%;
    display: block;
    object-fit: cover;
}}
.hero-meta {{
    flex-shrink: 0;
    text-align: center;
    padding-top: {round(4.0 * scale, 1)}mm;
}}
.hero-caption {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 13pt;
    color: {theme.text};
    line-height: 1.35;
}}
.hero-submeta {{
    font-size: 7.5pt;
    letter-spacing: 0.16em;
    text-transform: uppercase;
    color: {theme.muted};
    margin-top: {round(1.4 * scale, 1)}mm;
}}
.milestone-pill {{
    display: inline-block;
    background: {theme.section_bg};
    color: {theme.accent};
    border: 0.25mm solid {theme.gold};
    font-family: {theme.body_font};
    font-style: normal;
    font-size: 7.2pt;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    padding: {round(0.9 * scale, 1)}mm {round(3.0 * scale, 1)}mm;
    border-radius: 4mm;
    margin-bottom: {round(1.8 * scale, 1)}mm;
}}
.milestone-pill .star-icon {{
    display: inline-block;
    vertical-align: -0.35mm;
    margin-right: {round(1.4 * scale, 1)}mm;
}}

/* layouts de múltiplas fotos (split_2, grid_4, collage) */
.split-row {{ flex: 1; min-height: 0; display: flex; flex-direction: row; gap: {gap}mm; }}
.split-col {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: {gap}mm; }}
.grid4 {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: {gap}mm; }}
.grid4 .row {{ flex: 1; min-height: 0; display: flex; flex-direction: row; gap: {gap}mm; }}
.collage {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: {gap}mm; }}
.collage .top {{ flex: 3; min-height: 0; display: flex; }}
.collage .bottom {{ flex: 2; min-height: 0; display: flex; flex-direction: row; gap: {gap}mm; }}

.cell {{
    flex: 1;
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    background: {theme.surface};
    padding: {card_pad}mm {card_pad}mm {card_pad_b}mm {card_pad}mm;
    border: 0.25mm solid rgba(30, 35, 45, 0.07);
    box-shadow: 0 {round(1.2 * scale, 1)}mm {round(3.2 * scale, 1)}mm rgba(30, 35, 45, 0.08);
    border-radius: 1mm;
}}
.cell .frame {{ border-radius: 0.4mm; background: {theme.section_bg}; }}
.card-footer {{
    flex-shrink: 0;
    padding-top: {round(2.0 * scale, 1)}mm;
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: {round(2.5 * scale, 1)}mm;
}}
.card-caption {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 10pt;
    color: {theme.text};
    line-height: 1.25;
    flex: 1;
    min-width: 0;
}}
.card-date {{
    font-size: 7pt;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: {theme.muted};
    white-space: nowrap;
    flex-shrink: 0;
}}
.card-badge {{
    display: inline-block;
    font-family: {theme.body_font};
    font-style: normal;
    font-size: 6.5pt;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: {theme.accent};
    background: {theme.section_bg};
    border: 0.2mm solid {theme.gold};
    padding: 0.3mm 1.8mm;
    border-radius: 3mm;
    margin-right: 1.5mm;
}}

/* linha do tempo visual completa */
.timeline-head {{
    text-align: center;
    flex-shrink: 0;
    margin-bottom: {round(3.5 * scale, 1)}mm;
}}
.timeline-head .eyebrow {{
    font-size: 7.5pt;
    letter-spacing: 0.26em;
    text-transform: uppercase;
    color: {theme.muted};
    margin-top: {round(2.0 * scale, 1)}mm;
}}
.timeline-head h2 {{
    font-size: 27pt;
    color: {theme.accent};
    margin-top: {round(0.8 * scale, 1)}mm;
}}
.timeline-track {{
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    justify-content: center;
}}
.timeline-list {{
    display: flex;
    flex-direction: column;
    width: 100%;
}}
.tl-item {{
    display: flex;
    align-items: stretch;
    width: 100%;
}}
.tl-date {{
    width: {tl_date_w}mm;
    flex-shrink: 0;
    padding: {tl_item_pad}mm {round(3.5 * scale, 1)}mm {tl_item_pad}mm 0;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    justify-content: center;
    text-align: right;
}}
.tl-date-text {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 10.5pt;
    color: {theme.text};
    white-space: nowrap;
}}
.tl-age-badge {{
    display: inline-block;
    margin-top: {round(1.2 * scale, 1)}mm;
    font-size: 7pt;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: {theme.accent};
    background: {theme.section_bg};
    border: 0.2mm solid {theme.gold};
    padding: {round(0.6 * scale, 1)}mm {round(2.2 * scale, 1)}mm;
    border-radius: 3mm;
    white-space: nowrap;
}}
.tl-axis {{
    width: {tl_axis_w}mm;
    flex-shrink: 0;
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
}}
.tl-spine {{
    position: absolute;
    left: 50%;
    top: 0;
    bottom: 0;
    width: 0.4mm;
    margin-left: -0.2mm;
    background: {theme.gold};
    opacity: 0.7;
}}
.tl-item:first-child .tl-spine {{ top: 50%; }}
.tl-item:last-child .tl-spine {{ bottom: 50%; }}
.tl-item:first-child:last-child .tl-spine {{ display: none; }}
.tl-dot {{
    width: {tl_dot}mm;
    height: {tl_dot}mm;
    border-radius: 50%;
    background: {theme.surface};
    border: 0.65mm solid {theme.accent};
    box-shadow: 0 0 0 0.7mm {theme.bg};
    position: relative;
    z-index: 2;
}}
.tl-card-wrap {{
    flex: 1;
    min-width: 0;
    padding: {tl_item_pad}mm 0 {tl_item_pad}mm {round(3.5 * scale, 1)}mm;
    display: flex;
    align-items: center;
}}
.tl-card {{
    flex: 1;
    min-width: 0;
    background: {theme.surface};
    border: 0.2mm solid rgba(30, 35, 45, 0.07);
    border-left: 0.7mm solid {theme.gold};
    box-shadow: 0 {round(1.1 * scale, 1)}mm {round(3.0 * scale, 1)}mm rgba(30, 35, 45, 0.07);
    border-radius: 1.2mm;
    padding: {tl_card_pad}mm;
    display: flex;
    align-items: center;
    gap: {round(3.5 * scale, 1)}mm;
}}
.tl-thumb {{
    width: {tl_thumb}mm;
    height: {tl_thumb}mm;
    flex-shrink: 0;
    background: {theme.section_bg};
    padding: 0.8mm;
    border: 0.2mm solid rgba(30, 35, 45, 0.08);
    border-radius: 0.8mm;
    overflow: hidden;
}}
.tl-thumb img {{
    width: 100%;
    height: 100%;
    display: block;
    object-fit: cover;
    object-position: center 25%;
    border-radius: 0.4mm;
}}
.tl-body {{ flex: 1; min-width: 0; }}
.tl-title {{
    font-family: {theme.heading_font};
    font-size: 14.5pt;
    color: {theme.accent};
    line-height: 1.2;
}}
.tl-caption {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 10pt;
    color: {theme.muted};
    margin-top: {round(1.0 * scale, 1)}mm;
    line-height: 1.35;
}}

/* contracapa */
.back {{
    background: linear-gradient(
        165deg, {theme.cover_bg} 0%, {theme.section_bg} 55%, {theme.cover_bg} 100%
    );
}}
.back-inner {{
    max-width: 70%;
    display: flex;
    flex-direction: column;
    align-items: center;
}}
.back .quote-mark {{
    font-family: {theme.heading_font};
    font-size: 38pt;
    line-height: 0.7;
    color: {theme.gold};
    opacity: 0.7;
    margin-top: {round(3.5 * scale, 1)}mm;
}}
.back .quote {{
    font-family: {theme.heading_font};
    font-style: italic;
    font-size: 17pt;
    line-height: 1.65;
    color: {theme.text};
    margin-top: {round(1.5 * scale, 1)}mm;
}}
.back .baby-sign {{
    font-family: {theme.script_font};
    font-size: 22pt;
    color: {theme.accent};
    margin-top: {round(1.5 * scale, 1)}mm;
}}
.back .gen {{
    font-size: 7.5pt;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: {theme.muted};
    margin-top: {round(10 * scale, 1)}mm;
}}
""",
        scale,
    )


# ---- utilitários de layout -------------------------------------------------
def _archival_frames() -> str:
    return '<div class="archival-border"></div><div class="archival-border-inner"></div>'


def _running_chrome(
    baby_name: str | None, section_title: str | None, page_num: int | None
) -> tuple[str, str]:
    header = ""
    if baby_name or section_title:
        header = (
            '<div class="page-header">'
            f'<span class="hdr-baby">{esc(baby_name or "")}</span>'
            f'<span class="hdr-sec">{esc(section_title or "")}</span>'
            "</div>"
        )
    footer = f'<div class="page-footer">&mdash; {page_num:02d} &mdash;</div>' if page_num else ""
    return header, footer


def _section_date_span(section: AlbumSection) -> str:
    dates = [img.date_taken for pg in section.pages for img in pg.images]
    if not dates:
        return ""
    first, last = min(dates), max(dates)
    a, b = format_month_year_pt(first), format_month_year_pt(last)
    return a if a == b else f"{a} — {b}"


def _photo_submeta(img: AnalyzedImage, birth_date: datetime | None) -> str:
    parts = [format_date_pt(img.date_taken)]
    if birth_date is not None:
        parts.append(age_label(birth_date, img.date_taken))
    if img.location:
        parts.append(img.location)
    return "  ·  ".join(parts)


def _fit_hero_mat(iw: int, ih: int, page_size: tuple[int, int]) -> tuple[float, float]:
    """Calcula dimensões exatas (mm) do passe-partout sem distorção nem barras cinzas."""
    width, height = page_size
    m, scale = _page_metrics(width, height)
    mat_pad = round(3.0 * scale, 1)
    # Reserva espaço confortável para cabeçalho, legenda + submeta e rodapé.
    reserved_h = round((42.0 if height <= 215 else 46.0) * scale, 1)
    avail_w = max(40.0, width - 2 * m - 2 * mat_pad - 4.0)
    avail_h = max(40.0, height - 2 * m - reserved_h - 2 * mat_pad)
    ratio = iw / max(ih, 1)
    if avail_w / avail_h > ratio:
        img_h = avail_h
        img_w = img_h * ratio
    else:
        img_w = avail_w
        img_h = img_w / ratio
    return round(img_w + 2 * mat_pad, 1), round(img_h + 2 * mat_pad, 1)


# ---- templates de página ---------------------------------------------------
def _img_tag(store: ImageStore, img: AnalyzedImage) -> str | None:
    prepared = store.get(img)
    if not prepared:
        return None
    return f'<img src="{esc(prepared[0])}" alt="{esc(img.caption)}">'


def _frame(store: ImageStore, img: AnalyzedImage, mode: str) -> str | None:
    tag = _img_tag(store, img)
    return f'<div class="frame {mode}">{tag}</div>' if tag else None


def _cell(
    store: ImageStore,
    img: AnalyzedImage,
    mode: str = "cover-fit",
    *,
    show_date: bool = True,
) -> str | None:
    frame = _frame(store, img, mode)
    if not frame:
        return None
    badge = f'<span class="card-badge">{esc(img.milestone)}</span>' if img.milestone else ""
    cap_html = f'<div class="card-caption">{badge}{esc(img.caption)}</div>' if (
        img.caption or badge
    ) else ""
    date_html = (
        f'<div class="card-date">{esc(format_short_date_pt(img.date_taken))}</div>'
        if show_date
        else ""
    )
    footer = (
        f'<div class="card-footer">{cap_html}{date_html}</div>'
        if (cap_html or date_html)
        else ""
    )
    return f'<div class="cell">{frame}{footer}</div>'


def cover_page(
    album: AlbumModel,
    store: ImageStore,
    *,
    theme: Theme | None = None,
    scale: float = 1.0,
) -> str:
    gold = theme.gold if theme else "#bfa27a"
    photo = _frame(store, album.cover_image, "cover-fit") if album.cover_image else ""
    mat = f'<div class="cover-mat">{photo}</div>' if photo else ""
    return (
        '<section class="page cover">'
        f"{_archival_frames()}"
        '<div class="cover-top">'
        f"{_svg_botanical(gold, round(26 * scale, 1))}"
        f'<div class="sub">{esc(album.subtitle)}</div>'
        f"<h1>{esc(album.baby_name)}</h1>"
        "</div>"
        f"{mat}"
        '<div class="cover-bottom">'
        f"{_svg_rule(gold, round(38 * scale, 1))}"
        f'<div class="date">{esc(format_date_pt(album.birth_date))}</div>'
        "</div>"
        "</section>"
    )


def letter_page(
    album: AlbumModel,
    *,
    theme: Theme | None = None,
    scale: float = 1.0,
) -> str:
    if not album.intro_text:
        return ""
    gold = theme.gold if theme else "#bfa27a"
    paragraphs = "".join(f"<p>{esc(p)}</p>" for p in album.intro_text.split("\n") if p.strip())
    return (
        '<section class="page letter centered">'
        '<div class="letter-card">'
        f"{_svg_botanical(gold, round(26 * scale, 1))}"
        f"<h2>Para {esc(album.baby_name)}</h2>"
        f"{_svg_rule(gold, round(36 * scale, 1))}"
        f"{paragraphs}"
        f'<div class="letter-sign">{_svg_star(gold, round(3.0 * scale, 1))}</div>'
        "</div>"
        "</section>"
    )


def divider_page(
    section: AlbumSection,
    *,
    chapter_index: int | None = None,
    theme: Theme | None = None,
    scale: float = 1.0,
) -> str:
    gold = theme.gold if theme else "#bfa27a"
    eyebrow_parts: list[str] = []
    if chapter_index is not None:
        eyebrow_parts.append(f"Capítulo {chapter_index:02d}")
    if section.age_period and section.age_period.strip().lower() != section.title.strip().lower():
        eyebrow_parts.append(section.age_period)
    eyebrow = (
        f'<div class="chapter-num">{esc("  ·  ".join(eyebrow_parts))}</div>'
        if eyebrow_parts
        else ""
    )
    intro = f"<p>{esc(section.intro_text)}</p>" if section.intro_text else ""
    span = _section_date_span(section)
    span_html = f'<div class="date-span">{esc(span)}</div>' if span else ""
    return (
        '<section class="page divider centered">'
        f"{_archival_frames()}"
        '<div class="divider-inner">'
        f"{eyebrow}"
        f"{_svg_botanical(gold, round(28 * scale, 1))}"
        f"<h2>{esc(section.title)}</h2>"
        f"{_svg_rule(gold, round(40 * scale, 1))}"
        f"{intro}"
        f"{span_html}"
        "</div>"
        "</section>"
    )


def _hero_page(
    store: ImageStore,
    page: PageLayout,
    *,
    birth_date: datetime | None = None,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
    page_size: tuple[int, int] = (300, 300),
    theme: Theme | None = None,
) -> str | None:
    img = page.images[0]
    prepared = store.get(img)
    if not prepared:
        return None
    uri, iw, ih = prepared
    fw, fh = _fit_hero_mat(iw, ih, page_size)
    gold = theme.gold if theme else "#bfa27a"
    _, scale = _page_metrics(*page_size)
    header, footer = _running_chrome(baby_name, section_title, page_num)
    badge = (
        f'<div class="milestone-pill">{_svg_star(gold, round(2.3 * scale, 1))}'
        f"<span>{esc(img.milestone)}</span></div>"
        if img.milestone
        else ""
    )
    text = page.page_text or img.caption
    caption_html = f'<div class="hero-caption">{esc(text)}</div>' if text else ""
    submeta = _photo_submeta(img, birth_date)
    return (
        '<section class="page hero">'
        f"{header}"
        '<div class="hero-stage">'
        f'<div class="hero-mat" style="width:{fw}mm;height:{fh}mm;">'
        f'<img src="{esc(uri)}" alt="{esc(img.caption)}">'
        "</div></div>"
        '<div class="hero-meta">'
        f"{badge}{caption_html}"
        f'<div class="hero-submeta">{esc(submeta)}</div>'
        "</div>"
        f"{footer}"
        "</section>"
    )


def _is_portrait(store: ImageStore, img: AnalyzedImage) -> bool:
    prepared = store.get(img)
    return bool(prepared) and prepared[2] >= prepared[1]  # altura >= largura


def _readable(store: ImageStore, images: list[AnalyzedImage]) -> list[AnalyzedImage]:
    return [i for i in images if store.get(i)]


def _split_page(
    store: ImageStore,
    page: PageLayout,
    *,
    birth_date: datetime | None = None,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
    page_size: tuple[int, int] = (300, 300),
    theme: Theme | None = None,
) -> str | None:
    ok = _readable(store, page.images)
    if len(ok) < 2:
        return _single_fallback(
            store,
            ok,
            birth_date=birth_date,
            baby_name=baby_name,
            section_title=section_title,
            page_num=page_num,
            page_size=page_size,
            theme=theme,
        )
    cells = "".join(c for c in (_cell(store, i) for i in ok) if c)
    # Duas fotos em pé ficam lado a lado; as deitadas, empilhadas (SDD 7).
    cls = "split-row" if sum(_is_portrait(store, i) for i in ok) >= 2 else "split-col"
    header, footer = _running_chrome(baby_name, section_title, page_num)
    return f'<section class="page">{header}<div class="{cls}">{cells}</div>{footer}</section>'


def _grid_page(
    store: ImageStore,
    page: PageLayout,
    *,
    birth_date: datetime | None = None,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
    page_size: tuple[int, int] = (300, 300),
    theme: Theme | None = None,
) -> str | None:
    ok = _readable(store, page.images)
    if len(ok) < 2:
        return _single_fallback(
            store,
            ok,
            birth_date=birth_date,
            baby_name=baby_name,
            section_title=section_title,
            page_num=page_num,
            page_size=page_size,
            theme=theme,
        )
    return _rows(
        [c for c in (_cell(store, i) for i in ok) if c],
        baby_name=baby_name,
        section_title=section_title,
        page_num=page_num,
    )


def _rows(
    cells: list[str],
    *,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
) -> str:
    rows = [cells[i : i + 2] for i in range(0, len(cells), 2)]
    body = "".join(f'<div class="row">{"".join(r)}</div>' for r in rows)
    header, footer = _running_chrome(baby_name, section_title, page_num)
    return f'<section class="page">{header}<div class="grid4">{body}</div>{footer}</section>'


def _collage_page(
    store: ImageStore,
    page: PageLayout,
    *,
    birth_date: datetime | None = None,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
    page_size: tuple[int, int] = (300, 300),
    theme: Theme | None = None,
) -> str | None:
    ok = _readable(store, page.images)
    if len(ok) < 3:  # faltou foto: cai para o layout que couber
        return _grid_page(
            store,
            PageLayout("grid_4", ok, page.page_text),
            birth_date=birth_date,
            baby_name=baby_name,
            section_title=section_title,
            page_num=page_num,
            page_size=page_size,
            theme=theme,
        )
    cells = [_cell(store, i) for i in ok[:3]]
    header, footer = _running_chrome(baby_name, section_title, page_num)
    return (
        f'<section class="page">{header}<div class="collage">'
        f'<div class="top">{cells[0]}</div><div class="bottom">{cells[1]}{cells[2]}</div>'
        f"</div>{footer}</section>"
    )


def _single_fallback(
    store: ImageStore,
    images: list[AnalyzedImage],
    *,
    birth_date: datetime | None = None,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
    page_size: tuple[int, int] = (300, 300),
    theme: Theme | None = None,
) -> str | None:
    """Página com uma única foto legível (ou nenhuma, caso em que a página some)."""
    if not images:
        return None
    return _hero_page(
        store,
        PageLayout("hero", images[:1], images[0].caption or None),
        birth_date=birth_date,
        baby_name=baby_name,
        section_title=section_title,
        page_num=page_num,
        page_size=page_size,
        theme=theme,
    )


_PAGE_BUILDERS = {
    "hero": _hero_page,
    "split_2": _split_page,
    "grid_4": _grid_page,
    "collage": _collage_page,
}


def photo_page(
    store: ImageStore,
    page: PageLayout,
    *,
    birth_date: datetime | None = None,
    baby_name: str | None = None,
    section_title: str | None = None,
    page_num: int | None = None,
    page_size: tuple[int, int] = (300, 300),
    theme: Theme | None = None,
) -> str | None:
    builder = _PAGE_BUILDERS.get(page.layout_type)
    if builder is None:
        logger.warning("Layout desconhecido %r; usando grade", page.layout_type)
        builder = _grid_page
    return builder(
        store,
        page,
        birth_date=birth_date,
        baby_name=baby_name,
        section_title=section_title,
        page_num=page_num,
        page_size=page_size,
        theme=theme,
    )


def _timeline_item_html(
    img: AnalyzedImage, birth_date: datetime, store: ImageStore | None
) -> str:
    milestone_text = (img.milestone or "").strip()
    title = milestone_text[:1].upper() + milestone_text[1:] if milestone_text else ""
    caption = (img.caption or "").strip()
    # Evita repetir a legenda se for idêntica ao título do marco (ignorando pontuação final).
    show_caption = bool(caption) and (
        caption.rstrip("!.").lower() != milestone_text.rstrip("!.").lower()
    )
    cap_html = f'<div class="tl-caption">“{esc(caption)}”</div>' if show_caption else ""

    thumb_html = ""
    if store is not None:
        tag = _img_tag(store, img)
        if tag:
            thumb_html = f'<div class="tl-thumb">{tag}</div>'

    return (
        '<div class="tl-item">'
        '<div class="tl-date">'
        f'<div class="tl-date-text">{esc(format_date_pt(img.date_taken))}</div>'
        f'<div class="tl-age-badge">{esc(age_label(birth_date, img.date_taken))}</div>'
        "</div>"
        '<div class="tl-axis"><div class="tl-spine"></div><div class="tl-dot"></div></div>'
        '<div class="tl-card-wrap">'
        '<div class="tl-card">'
        f"{thumb_html}"
        '<div class="tl-body">'
        f'<div class="tl-title">{esc(title)}</div>'
        f"{cap_html}"
        "</div></div></div></div>"
    )


def timeline_pages(
    album: AlbumModel,
    store: ImageStore | None = None,
    *,
    theme: Theme | None = None,
    scale: float = 1.0,
    start_page_num: int | None = None,
) -> list[str]:
    """Páginas da linha do tempo visual com eixo vertical, idade e miniaturas (T-034)."""
    seen: dict[int, AnalyzedImage] = {}
    for s in album.sections:
        for p in s.pages:
            for i in p.images:
                if i.milestone:
                    seen[id(i)] = i
    milestones = sorted(seen.values(), key=lambda i: i.date_taken)
    gold = theme.gold if theme else "#bfa27a"
    pages = []
    for idx, start in enumerate(range(0, len(milestones), TIMELINE_ENTRIES_PER_PAGE)):
        chunk = milestones[start : start + TIMELINE_ENTRIES_PER_PAGE]
        page_num = (start_page_num + idx) if start_page_num is not None else None
        header, footer = _running_chrome(album.baby_name, "Nossos marcos", page_num)
        entries = "".join(_timeline_item_html(i, album.birth_date, store) for i in chunk)
        pages.append(
            '<section class="page timeline">'
            f"{header}"
            '<div class="timeline-head">'
            f"{_svg_botanical(gold, round(24 * scale, 1))}"
            '<div class="eyebrow">Marcos do crescimento</div>'
            "<h2>Nossos marcos</h2>"
            f"{_svg_rule(gold, round(34 * scale, 1))}"
            "</div>"
            '<div class="timeline-track">'
            f'<div class="timeline-list">{entries}</div>'
            "</div>"
            f"{footer}"
            "</section>"
        )
    return pages


def back_cover(
    generated_on: datetime,
    *,
    baby_name: str | None = None,
    theme: Theme | None = None,
    scale: float = 1.0,
) -> str:
    gold = theme.gold if theme else "#bfa27a"
    sign_html = f'<div class="baby-sign">{esc(baby_name)}</div>' if baby_name else ""
    return (
        '<section class="page back centered">'
        f"{_archival_frames()}"
        '<div class="back-inner">'
        f"{_svg_botanical(gold, round(28 * scale, 1))}"
        '<div class="quote-mark">“</div>'
        f'<div class="quote">{esc(BACK_COVER_QUOTE)}</div>'
        f"{_svg_rule(gold, round(36 * scale, 1))}"
        f"{sign_html}"
        f'<div class="gen">Álbum gerado em {esc(format_date_pt(generated_on))}</div>'
        "</div>"
        "</section>"
    )


# ---- orquestração (T-036) --------------------------------------------------
def build_html(
    album: AlbumModel,
    store: ImageStore,
    *,
    theme: Theme,
    size: tuple[int, int],
    generated_on: datetime,
    include_timeline: bool = True,
    fonts_dir: Path | None = None,
) -> str:
    _, scale = _page_metrics(*size)
    pages: list[str] = [cover_page(album, store, theme=theme, scale=scale)]
    letter = letter_page(album, theme=theme, scale=scale)
    if letter:
        pages.append(letter)

    for chapter_idx, section in enumerate(album.sections, start=1):
        pages.append(
            divider_page(section, chapter_index=chapter_idx, theme=theme, scale=scale)
        )
        for pg in section.pages:
            rendered = photo_page(
                store,
                pg,
                birth_date=album.birth_date,
                baby_name=album.baby_name,
                section_title=section.title,
                page_num=len(pages) + 1,
                page_size=size,
                theme=theme,
            )
            if rendered:
                pages.append(rendered)

    if include_timeline:
        pages.extend(
            timeline_pages(
                album,
                store,
                theme=theme,
                scale=scale,
                start_page_num=len(pages) + 1,
            )
        )
    pages.append(
        back_cover(generated_on, baby_name=album.baby_name, theme=theme, scale=scale)
    )
    body = "\n".join(p for p in pages if p)
    return (
        '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
        f"<title>{esc(album.baby_name)} - Álbum</title>"
        f"<style>{build_css(theme, *size, fonts_dir=fonts_dir)}</style></head>"
        f"<body>{body}</body></html>"
    )


def render(
    album: AlbumModel,
    output_path: str | Path,
    *,
    theme: str | Theme = "pastel_blue",
    page_size: str = "square_30",
    include_timeline: bool = True,
    fonts_dir: str | Path | None = None,
    generated_on: datetime | None = None,
) -> bool:
    """Contrato do SDD: gera o PDF e devolve True; levanta PDFGenerationError em falha."""
    theme_obj = (
        theme if isinstance(theme, Theme) else get_theme(theme)
    )  # ConfigError antes de qualquer trabalho
    size = get_page_size(page_size)
    if not album.sections:
        raise PDFGenerationError("Álbum sem fotos: nada para renderizar")
    try:
        from weasyprint import HTML
    except (ImportError, OSError) as exc:  # OSError: bibliotecas do sistema (Pango) ausentes
        raise PDFGenerationError(f"WeasyPrint indisponível: {exc}") from exc

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="pbb_") as tmp:
            store = ImageStore(Path(tmp))
            doc = build_html(
                album,
                store,
                theme=theme_obj,
                size=size,
                generated_on=generated_on or datetime.now(timezone.utc),
                include_timeline=include_timeline,
                fonts_dir=Path(fonts_dir) if fonts_dir else None,
            )
            HTML(string=doc, base_url=tmp).write_pdf(str(out))
    except PDFGenerationError:
        raise
    except Exception as exc:
        out.unlink(missing_ok=True)
        raise PDFGenerationError(f"Falha ao gerar o PDF: {exc}") from exc
    logger.info("PDF gerado: %s", out)
    return True
