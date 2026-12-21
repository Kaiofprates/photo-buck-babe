"""Modelo de dados do álbum (SDD, seção 4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass(kw_only=True)
class ImageInfo:
    file_path: str
    drive_id: str
    date_taken: datetime  # sempre timezone-aware (UTC)
    width: int
    height: int
    date_source: str = "exif"  # exif | filename | drive
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    camera: Optional[str] = None
    format: Optional[str] = None


@dataclass(kw_only=True)
class AnalyzedImage(ImageInfo):
    caption: str
    quality_score: int  # 1 a 10
    milestone: Optional[str] = None


@dataclass
class PageLayout:
    layout_type: str  # hero | split_2 | grid_4 | collage
    images: list[AnalyzedImage]
    page_text: Optional[str] = None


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
    cover_image: Optional[AnalyzedImage] = None
    intro_text: str = ""
    subtitle: str = "Álbum de memórias"
