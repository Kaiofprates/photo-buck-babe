"""Gerador do PDF do álbum via HTML/CSS + WeasyPrint (Épico 6)."""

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
from .pdf_themes import Theme, format_date_pt, get_page_size, get_theme

logger = logging.getLogger(__name__)

MAX_EMBED_SIDE = 1600  # SDD 10: reduz as fotos antes de embutir
TIMELINE_ENTRIES_PER_PAGE = 8
BACK_COVER_QUOTE = "Os dias passam devagar, mas os anos voam. Guarde cada instante."


def esc(text: object) -> str:
    """Todo texto vindo do usuário ou da IA passa por aqui antes de entrar no HTML."""
    return html.escape(str(text or ""), quote=True)


# ---- imagens -------------------------------------------------------------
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
                im.save(out, "JPEG", quality=88)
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
    """Escala todos os tamanhos em pt (as fontes foram desenhadas para A4)."""
    return re.sub(r"(\d+(?:\.\d+)?)pt", lambda m: f"{float(m[1]) * factor:.1f}pt", css)


def build_css(theme: Theme, width: int, height: int, fonts_dir: Path | None = None) -> str:
    m = round(min(width, height) * 0.06)  # margem proporcional ao formato
    scale = max(1.0, min(width, height) / 210)  # A4 = 1x; 30x30 cm = ~1.4x
    return _scale_pt(
        f"""
{_fonts_css(fonts_dir)}
@page {{ size: {width}mm {height}mm; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: {theme.body_font}; color: {theme.text}; }}
.page {{ width: {width}mm; height: {height}mm; padding: {m}mm; overflow: hidden;
        page-break-after: always; background: {theme.bg}; position: relative;
        display: flex; flex-direction: column; }}
.page:last-child {{ page-break-after: auto; }}
h1, h2, h3 {{ font-family: {theme.heading_font}; font-weight: normal; margin: 0; }}
.frame {{ flex: 1; min-height: 0; min-width: 0; overflow: hidden; border-radius: 3mm;
         background: #f1f3f5; }}
.frame img {{ width: 100%; height: 100%; display: block; }}
.contain img {{ object-fit: contain; }}
.cover-fit img {{ object-fit: cover; }}
.caption {{ text-align: center; font-style: italic; color: {theme.muted};
           font-size: 11pt; padding-top: 4mm; min-height: 12mm; }}
.tag {{ display: inline-block; background: {theme.section_bg}; color: {theme.accent};
       font-size: 8pt; letter-spacing: .08em; text-transform: uppercase;
       padding: 1mm 3mm; border-radius: 4mm; margin-right: 2mm; font-style: normal; }}

/* capa */
.cover {{ background: {theme.cover_bg}; align-items: center; text-align: center; }}
.cover h1 {{ font-size: 40pt; color: {theme.accent}; margin: 2mm 0 1mm; }}
.cover .sub {{ font-size: 13pt; color: {theme.muted}; letter-spacing: .12em;
              text-transform: uppercase; margin-bottom: 6mm; }}
.cover .frame {{ width: 100%; border: 2.5mm solid #fff; border-radius: 4mm; }}
.cover .date {{ font-size: 14pt; padding-top: 6mm; color: {theme.text}; }}

/* texto solto (carta, separador, contracapa) */
.centered {{ justify-content: center; align-items: center; text-align: center; }}
.letter {{ background: {theme.bg}; }}
.letter h2, .divider h2 {{ font-size: 30pt; color: {theme.accent}; }}
.letter p, .divider p {{ font-size: 14pt; line-height: 1.7; max-width: 140mm; }}
.divider {{ background: {theme.section_bg}; }}
.divider .period {{ font-size: 10pt; letter-spacing: .2em; text-transform: uppercase;
                   color: {theme.accent}; margin-bottom: 6mm; }}
.rule {{ width: 30mm; height: .6mm; background: {theme.accent}; margin: 6mm auto; }}
.back {{ background: {theme.cover_bg}; }}
.back .quote {{ font-family: {theme.heading_font}; font-style: italic; font-size: 16pt;
               max-width: 130mm; line-height: 1.6; }}
.back .gen {{ font-size: 10pt; color: {theme.muted}; margin-top: 12mm; }}

/* layouts de foto */
.split-row {{ flex: 1; min-height: 0; display: flex; flex-direction: row; gap: 5mm; }}
.split-col {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 5mm; }}
.cell {{ flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; }}
.cell .caption {{ font-size: 9pt; padding-top: 2mm; min-height: 8mm; }}
.grid4 {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 5mm; }}
.grid4 .row {{ flex: 1; min-height: 0; display: flex; flex-direction: row; gap: 5mm; }}
.collage {{ flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 5mm; }}
.collage .top {{ flex: 3; min-height: 0; display: flex; }}
.collage .bottom {{ flex: 2; min-height: 0; display: flex; flex-direction: row; gap: 5mm; }}

/* linha do tempo */
.timeline h2 {{ font-size: 26pt; color: {theme.accent}; text-align: center; margin-bottom: 8mm; }}
.entry {{ display: flex; align-items: baseline; padding: 3mm 0;
         border-bottom: .3mm solid {theme.section_bg}; }}
.entry .when {{ width: 42mm; font-size: 9.5pt; color: {theme.muted}; }}
.entry .what {{ flex: 1; font-size: 13pt; }}
.entry .age {{ font-size: 9.5pt; color: {theme.accent}; }}
""",
        scale,
    )


# ---- templates de página ---------------------------------------------------
def _img_tag(store: ImageStore, img: AnalyzedImage) -> str | None:
    prepared = store.get(img)
    if not prepared:
        return None
    return f'<img src="{esc(prepared[0])}" alt="{esc(img.caption)}">'


def _frame(store: ImageStore, img: AnalyzedImage, mode: str) -> str | None:
    tag = _img_tag(store, img)
    return f'<div class="frame {mode}">{tag}</div>' if tag else None


def _cell(store: ImageStore, img: AnalyzedImage, mode: str = "cover-fit") -> str | None:
    frame = _frame(store, img, mode)
    if not frame:
        return None
    cap = f'<div class="caption">{esc(img.caption)}</div>' if img.caption else ""
    return f'<div class="cell">{frame}{cap}</div>'


def cover_page(album: AlbumModel, store: ImageStore) -> str:
    photo = _frame(store, album.cover_image, "cover-fit") if album.cover_image else ""
    return (
        '<section class="page cover">'
        f"<h1>{esc(album.baby_name)}</h1>"
        f'<div class="sub">{esc(album.subtitle)}</div>'
        f"{photo or ''}"
        f'<div class="date">{esc(format_date_pt(album.birth_date))}</div>'
        "</section>"
    )


def letter_page(album: AlbumModel) -> str:
    if not album.intro_text:
        return ""
    paragraphs = "".join(f"<p>{esc(p)}</p>" for p in album.intro_text.split("\n") if p.strip())
    return (
        '<section class="page letter centered">'
        f'<h2>Para {esc(album.baby_name)}</h2><div class="rule"></div>{paragraphs}'
        "</section>"
    )


def divider_page(section: AlbumSection) -> str:
    intro = f"<p>{esc(section.intro_text)}</p>" if section.intro_text else ""
    return (
        '<section class="page divider centered">'
        f'<div class="period">{esc(section.age_period)}</div>'
        f'<h2>{esc(section.title)}</h2><div class="rule"></div>{intro}'
        "</section>"
    )


def _hero_page(store: ImageStore, page: PageLayout) -> str | None:
    img = page.images[0]
    frame = _frame(store, img, "contain")
    if not frame:
        return None
    tag = f'<span class="tag">{esc(img.milestone)}</span>' if img.milestone else ""
    text = page.page_text or img.caption
    return (
        f'<section class="page hero">{frame}<div class="caption">{tag}{esc(text)}</div></section>'
    )


def _is_portrait(store: ImageStore, img: AnalyzedImage) -> bool:
    prepared = store.get(img)
    return bool(prepared) and prepared[2] >= prepared[1]  # altura >= largura


def _readable(store: ImageStore, images: list[AnalyzedImage]) -> list[AnalyzedImage]:
    return [i for i in images if store.get(i)]


def _split_page(store: ImageStore, page: PageLayout) -> str | None:
    ok = _readable(store, page.images)
    if len(ok) < 2:
        return _single_fallback(store, ok)
    cells = "".join(c for c in (_cell(store, i) for i in ok) if c)
    # Duas fotos em pé ficam lado a lado; as deitadas, empilhadas (SDD 7).
    cls = "split-row" if sum(_is_portrait(store, i) for i in ok) >= 2 else "split-col"
    return f'<section class="page"><div class="{cls}">{cells}</div></section>'


def _grid_page(store: ImageStore, page: PageLayout) -> str | None:
    ok = _readable(store, page.images)
    if len(ok) < 2:
        return _single_fallback(store, ok)
    return _rows([c for c in (_cell(store, i) for i in ok) if c])


def _rows(cells: list[str]) -> str:
    rows = [cells[i : i + 2] for i in range(0, len(cells), 2)]
    body = "".join(f'<div class="row">{"".join(r)}</div>' for r in rows)
    return f'<section class="page"><div class="grid4">{body}</div></section>'


def _collage_page(store: ImageStore, page: PageLayout) -> str | None:
    ok = _readable(store, page.images)
    if len(ok) < 3:  # faltou foto: cai para o layout que couber
        return _grid_page(store, PageLayout("grid_4", ok, page.page_text))
    cells = [_cell(store, i) for i in ok[:3]]
    return (
        '<section class="page"><div class="collage">'
        f'<div class="top">{cells[0]}</div><div class="bottom">{cells[1]}{cells[2]}</div>'
        "</div></section>"
    )


def _single_fallback(store: ImageStore, images: list[AnalyzedImage]) -> str | None:
    """Página com uma única foto legível (ou nenhuma, caso em que a página some)."""
    if not images:
        return None
    return _hero_page(store, PageLayout("hero", images[:1], images[0].caption or None))


_PAGE_BUILDERS = {
    "hero": _hero_page,
    "split_2": _split_page,
    "grid_4": _grid_page,
    "collage": _collage_page,
}


def photo_page(store: ImageStore, page: PageLayout) -> str | None:
    builder = _PAGE_BUILDERS.get(page.layout_type)
    if builder is None:
        logger.warning("Layout desconhecido %r; usando grade", page.layout_type)
        builder = _grid_page
    return builder(store, page)


def timeline_pages(album: AlbumModel) -> list[str]:
    """Página opcional com os marcos em ordem cronológica (T-034)."""
    seen: dict[int, AnalyzedImage] = {}
    for s in album.sections:
        for p in s.pages:
            for i in p.images:
                if i.milestone:
                    seen[id(i)] = i
    milestones = sorted(seen.values(), key=lambda i: i.date_taken)
    pages = []
    for start in range(0, len(milestones), TIMELINE_ENTRIES_PER_PAGE):
        chunk = milestones[start : start + TIMELINE_ENTRIES_PER_PAGE]
        entries = "".join(
            '<div class="entry">'
            f'<div class="when">{esc(format_date_pt(i.date_taken))}</div>'
            f'<div class="what">{esc(i.milestone).capitalize()}</div>'
            f'<div class="age">{esc(age_label(album.birth_date, i.date_taken))}</div></div>'
            for i in chunk
        )
        pages.append(f'<section class="page timeline"><h2>Nossos marcos</h2>{entries}</section>')
    return pages


def back_cover(generated_on: datetime) -> str:
    return (
        '<section class="page back centered">'
        f'<div class="quote">{esc(BACK_COVER_QUOTE)}</div><div class="rule"></div>'
        f'<div class="gen">Álbum gerado em {esc(format_date_pt(generated_on))}</div>'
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
    pages = [cover_page(album, store), letter_page(album)]
    for section in album.sections:
        pages.append(divider_page(section))
        pages.extend(p for p in (photo_page(store, pg) for pg in section.pages) if p)
    if include_timeline:
        pages.extend(timeline_pages(album))
    pages.append(back_cover(generated_on))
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
