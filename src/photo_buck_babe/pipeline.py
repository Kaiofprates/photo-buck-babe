"""Pipeline completo: Drive -> metadados -> Gemini -> timeline -> PDF (T-038, T-039)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from tqdm import tqdm

from .exceptions import GeminiError, GoogleDriveError, MetadataError
from .metadata_extractor import extract_exif
from .models import AnalyzedImage
from .pdf_generator import render
from .timeline_builder import build_album

logger = logging.getLogger(__name__)

PREVIEW_PHOTOS = 10
NEUTRAL_ANALYSIS = {"caption": "", "milestone": None, "quality": 5}


@dataclass
class PipelineResult:
    output: Path
    listed: int = 0
    downloaded: int = 0
    analyzed: int = 0
    in_album: int = 0
    skipped: list[str] = field(default_factory=list)


class AnalysisCache:
    """Guarda as análises do Gemini em JSON para não gastar quota ao repetir a execução."""

    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._data: dict[str, dict[str, Any]] = {}
        if path and path.is_file():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                logger.warning("Cache de análises ilegível; começando vazio: %s", path)

    def get(self, key: str) -> dict[str, Any] | None:
        return self._data.get(key)

    def put(self, key: str, value: dict[str, Any]) -> None:
        self._data[key] = value
        if self._path:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self._path)


def sample_evenly(items: list, n: int) -> list:
    """Escolhe n itens espaçados, para a prévia cobrir vários períodos e não só o início."""
    if len(items) <= n:
        return list(items)
    step = (len(items) - 1) / (n - 1)
    return [items[round(i * step)] for i in range(n)]


def run_pipeline(
    *,
    connector: Any,
    analyzer: Any,
    folder_id: str,
    baby_name: str,
    birth_date: datetime,
    output: Path,
    cache_dir: Path,
    theme: Any = "pastel_blue",
    page_size: str = "square_30",
    subtitle: str | None = None,
    include_timeline: bool = True,
    fonts_dir: Path | None = None,
    max_images: int = 100,
    preview: bool = False,
    force_download: bool = False,
    reanalyze: bool = False,
    show_progress: bool = True,
) -> PipelineResult:
    result = PipelineResult(output=output)

    # 1. Drive: listar e baixar
    files = connector.list_images(folder_id)
    result.listed = len(files)
    if not files:
        raise GoogleDriveError(f"Nenhuma imagem JPEG/PNG/HEIC encontrada na pasta {folder_id}")
    if preview:
        files = sample_evenly(files, PREVIEW_PHOTOS)
        logger.info("Modo preview: %d de %d fotos", len(files), result.listed)

    images_dir = cache_dir / "images" / folder_id
    downloaded: list[tuple[Any, Path]] = []
    for f in tqdm(files, desc="Baixando", unit="foto", disable=not show_progress):
        try:
            downloaded.append((f, connector.download_file(f, images_dir, force=force_download)))
        except GoogleDriveError as exc:
            logger.error("Pulando %s: %s", f.name, exc)
            result.skipped.append(f.name)
    result.downloaded = len(downloaded)

    # 2. Metadados
    infos = []
    for f, path in downloaded:
        try:
            infos.append(
                (
                    f,
                    extract_exif(
                        path,
                        drive_id=f.id,
                        drive_modified=f.modified_time,
                        drive_created=f.created_time,
                    ),
                )
            )
        except MetadataError as exc:
            logger.warning("Pulando %s: %s", f.name, exc)
            result.skipped.append(f.name)

    # 3. Gemini
    cache = AnalysisCache(cache_dir / f"analysis_{folder_id}.json")
    analyzed: list[AnalyzedImage] = []
    ai_ok = 0
    for f, info in tqdm(infos, desc="Analisando", unit="foto", disable=not show_progress):
        key = f"{f.id}:{f.md5 or f.modified_time}"
        analysis = None if reanalyze else cache.get(key)
        if analysis is None:
            try:
                analysis = analyzer.analyze_image(info.file_path)
                cache.put(key, analysis)
            except GeminiError as exc:
                logger.warning("Sem análise de %s (%s); usando valores neutros", f.name, exc)
                analysis = dict(NEUTRAL_ANALYSIS)
            else:
                ai_ok += 1
        else:
            ai_ok += 1
        analyzed.append(
            AnalyzedImage(
                **vars(info),
                caption=analysis.get("caption") or "",
                quality_score=int(analysis.get("quality") or 5),
                milestone=analysis.get("milestone"),
            )
        )
    result.analyzed = ai_ok
    if infos and ai_ok == 0:
        raise GeminiError(
            "O Gemini não analisou nenhuma foto; confira a chave, a quota e os modelos"
        )
    if not analyzed:
        raise MetadataError("Nenhuma foto utilizável (todas sem data ou ilegíveis)")

    # 4. Timeline e 5. PDF
    album = build_album(baby_name, birth_date, analyzed, analyzer, max_images=max_images)
    if subtitle:
        album.subtitle = subtitle
    result.in_album = sum(len(p.images) for s in album.sections for p in s.pages)
    render(
        album,
        output,
        theme=theme,
        page_size=page_size,
        include_timeline=include_timeline,
        fonts_dir=fonts_dir,
    )
    return result
