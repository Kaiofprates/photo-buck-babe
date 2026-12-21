"""Timeline Builder: ordena, agrupa por idade, seleciona fotos e monta o AlbumModel (Épico 5)."""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime
from typing import Any

from PIL import Image, UnidentifiedImageError

from .dates import age_in_months, age_label
from .exceptions import GeminiError
from .models import AlbumModel, AlbumSection, AnalyzedImage, PageLayout

logger = logging.getLogger(__name__)

MILESTONE_BONUS = 3
HERO_QUALITY = 9  # fotos com nota >= 9 ganham página inteira


# ---- T-023: ordenação -------------------------------------------------------
def sort_chronologically(images: list[AnalyzedImage]) -> list[AnalyzedImage]:
    """Ordena por data; empates (mesmo segundo) são desfeitos pelo caminho, de forma estável."""
    return sorted(images, key=lambda i: (i.date_taken, i.file_path))


# ---- T-024: agrupamento por período ----------------------------------------
def group_by_period(
    images: list[AnalyzedImage], birth_date: datetime
) -> dict[int, list[AnalyzedImage]]:
    """Agrupa pelo mês de idade (-1 = antes do nascimento, 0 = recém-nascido, 1 = 1 mês...)."""
    groups: dict[int, list[AnalyzedImage]] = defaultdict(list)
    for img in sort_chronologically(images):
        groups[max(-1, age_in_months(birth_date, img.date_taken))].append(img)
    return dict(sorted(groups.items()))


def section_title(month_index: int, label: str) -> str:
    if month_index <= 0:
        return label  # "Antes do nascimento" / "Recém-nascido"
    return f"Com {label}"


# ---- T-025: seleção das melhores fotos -------------------------------------
def score(img: AnalyzedImage) -> int:
    return img.quality_score + (MILESTONE_BONUS if img.milestone else 0)


def dhash(path: str, size: int = 8) -> int | None:
    """Hash perceptual de diferença; None se o arquivo não puder ser lido."""
    try:
        with Image.open(path) as im:
            small = im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
            px = small.tobytes()  # modo L: 1 byte por pixel
    except (OSError, UnidentifiedImageError):
        return None
    bits = 0
    for row in range(size):
        for col in range(size):
            bits = (bits << 1) | (px[row * (size + 1) + col] > px[row * (size + 1) + col + 1])
    return bits


def select_best(
    images: list[AnalyzedImage],
    *,
    max_count: int,
    min_quality: int = 4,
    dup_distance: int = 5,
    _hashes: dict[str, int | None] | None = None,
) -> list[AnalyzedImage]:
    """Descarta fotos fracas e duplicadas, limita a quantidade e mantém a ordem cronológica."""
    hashes = _hashes if _hashes is not None else {}

    def h(img: AnalyzedImage) -> int | None:
        if img.file_path not in hashes:
            hashes[img.file_path] = dhash(img.file_path)
        return hashes[img.file_path]

    candidates = [i for i in images if i.quality_score >= min_quality or i.milestone]
    accepted: list[AnalyzedImage] = []
    for img in sorted(candidates, key=lambda i: (-score(i), i.date_taken, i.file_path)):
        hi = h(img)
        if hi is not None and any(
            (ha := h(a)) is not None and bin(hi ^ ha).count("1") <= dup_distance for a in accepted
        ):
            logger.debug("Duplicata descartada: %s", img.file_path)
            continue
        accepted.append(img)
        if len(accepted) >= max_count:
            break
    return sort_chronologically(accepted)


# ---- T-026: páginas e layouts ----------------------------------------------
def _is_hero(img: AnalyzedImage) -> bool:
    return bool(img.milestone) or img.quality_score >= HERO_QUALITY


def _flush(buffer: list[AnalyzedImage]) -> list[PageLayout]:
    pages: list[PageLayout] = []
    rest = list(buffer)
    while len(rest) >= 4:
        pages.append(PageLayout("grid_4", rest[:4], None))
        rest = rest[4:]
    if len(rest) == 3:
        pages.append(PageLayout("collage", rest, None))
    elif len(rest) == 2:
        pages.append(PageLayout("split_2", rest, None))
    elif len(rest) == 1:
        pages.append(PageLayout("hero", rest, rest[0].caption or None))
    return pages


def layout_pages(images: list[AnalyzedImage]) -> list[PageLayout]:
    """Destaques ganham página inteira; as demais vão para grades, sem trocar a ordem."""
    pages: list[PageLayout] = []
    buffer: list[AnalyzedImage] = []
    for img in images:
        if _is_hero(img):
            pages.extend(_flush(buffer))
            buffer = []
            pages.append(PageLayout("hero", [img], img.caption or None))
        else:
            buffer.append(img)
    pages.extend(_flush(buffer))
    return pages


# ---- textos ----------------------------------------------------------------
def _highlights(images: list[AnalyzedImage], limit: int = 4) -> list[str]:
    milestones = list(dict.fromkeys(i.milestone for i in images if i.milestone))
    if milestones:
        return milestones[:limit]
    best = sorted(images, key=lambda i: -i.quality_score)[:3]
    return [i.caption for i in best if i.caption]


def _safe_intro(analyzer: Any, period: str, highlights: list[str], baby_name: str) -> str:
    if analyzer is None:
        return ""
    try:
        return analyzer.generate_section_intro(period, highlights, baby_name)
    except GeminiError as exc:
        logger.warning("Sem texto de abertura para %r: %s", period, exc)
        return ""


# ---- T-027: montagem final -------------------------------------------------
def build_album(
    baby_name: str,
    dob: datetime,
    images: list[AnalyzedImage],
    analyzer: Any | None = None,
    *,
    max_images: int = 100,
    max_per_section: int = 12,
    min_quality: int = 4,
    dup_distance: int = 5,
) -> AlbumModel:
    """Contrato do SDD, com extras opcionais. `analyzer` gera os textos; sem ele ficam vazios."""
    hashes: dict[str, int | None] = {}
    selected_by_month: dict[int, list[AnalyzedImage]] = {}
    for month, imgs in group_by_period(images, dob).items():
        chosen = select_best(
            imgs,
            max_count=max_per_section,
            min_quality=min_quality,
            dup_distance=dup_distance,
            _hashes=hashes,
        )
        if chosen:
            selected_by_month[month] = chosen

    # Limite global: remove as piores fotos de todo o álbum.
    all_selected = [i for imgs in selected_by_month.values() for i in imgs]
    if len(all_selected) > max_images:
        keep = {
            id(i)
            for i in sorted(all_selected, key=lambda i: (-score(i), i.date_taken))[:max_images]
        }
        selected_by_month = {
            m: [i for i in imgs if id(i) in keep] for m, imgs in selected_by_month.items()
        }
        selected_by_month = {m: imgs for m, imgs in selected_by_month.items() if imgs}
        all_selected = [i for imgs in selected_by_month.values() for i in imgs]

    sections: list[AlbumSection] = []
    for month, imgs in selected_by_month.items():
        label = age_label(dob, imgs[0].date_taken)
        sections.append(
            AlbumSection(
                title=section_title(month, label),
                age_period=label,
                intro_text=_safe_intro(analyzer, label, _highlights(imgs), baby_name),
                pages=layout_pages(imgs),
            )
        )

    # Capa: melhor foto do período mais antigo (SDD, seção 7).
    cover = None
    if selected_by_month:
        first_month = (
            next(m for m in selected_by_month if m >= 0)
            if any(m >= 0 for m in selected_by_month)
            else next(iter(selected_by_month))
        )
        cover = max(selected_by_month[first_month], key=score)

    album = AlbumModel(baby_name=baby_name, birth_date=dob, sections=sections, cover_image=cover)
    if all_selected:
        album.intro_text = _safe_intro(
            analyzer, "nossa jornada até aqui", _highlights(all_selected), baby_name
        )
    logger.info("Álbum montado: %d fotos em %d seções", len(all_selected), len(sections))
    return album
