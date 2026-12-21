"""Modelo de dados do álbum (SDD, seção 4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(kw_only=True)
class ImageInfo:
    file_path: str
    drive_id: str
    date_taken: datetime  # sempre timezone-aware (UTC)
    width: int
    height: int
    date_source: str = "exif"  # exif | filename | drive
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    camera: str | None = None
    format: str | None = None


@dataclass(kw_only=True)
class AnalyzedImage(ImageInfo):
    caption: str
    quality_score: int  # 1 a 10
    milestone: str | None = None


@dataclass
class PageLayout:
    layout_type: str  # hero | split_2 | grid_4 | collage
    images: list[AnalyzedImage]
    page_text: str | None = None


@dataclass
class AlbumSection:
    title: str
    age_period: str
    intro_text: str
    pages: list[PageLayout] = field(default_factory=list)


@dataclass
class AlbumModel:
    baby_name: str
    birth_date: datetime
    sections: list[AlbumSection] = field(default_factory=list)
    cover_image: AnalyzedImage | None = None
    intro_text: str = ""
    subtitle: str = "Álbum de memórias"
