"""Gera um álbum de exemplo com fotos sintéticas, para conferir o layout do PDF.

Uso: python scripts/make_sample_album.py saida.pdf [tema] [formato]
"""

from __future__ import annotations

import colorsys
import random
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw

from photo_buck_babe.models import AlbumModel, AlbumSection, AnalyzedImage, PageLayout
from photo_buck_babe.pdf_generator import render

BIRTH = datetime(2023, 1, 10, tzinfo=timezone.utc)


def fake_photo(path: Path, size: tuple[int, int], hue: float) -> None:
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(size[1]):
        r, g, b = colorsys.hsv_to_rgb(hue, 0.35, 0.95 - 0.35 * y / size[1])
        d.line([(0, y), (size[0], y)], fill=(int(r * 255), int(g * 255), int(b * 255)))
    d.ellipse(
        [size[0] * 0.3, size[1] * 0.25, size[0] * 0.7, size[1] * 0.75], outline="white", width=8
    )
    img.save(path, "JPEG")


def build_sample(workdir: Path) -> AlbumModel:
    rnd = random.Random(7)
    shapes = [(1200, 800), (800, 1200), (1000, 1000)]
    counter = 0

    def photo(
        days: int, caption: str, milestone: str | None = None, q: int = 7, shape=None
    ) -> AnalyzedImage:
        nonlocal counter
        counter += 1
        path = workdir / f"p{counter}.jpg"
        fake_photo(path, shape or rnd.choice(shapes), rnd.random())
        return AnalyzedImage(
            file_path=str(path),
            drive_id=f"p{counter}",
            date_taken=BIRTH + timedelta(days=days),
            width=1,
            height=1,
            caption=caption,
            quality_score=q,
            milestone=milestone,
        )

    nb = [
        photo(2, "Chegou o nosso tesouro", q=9, shape=(800, 1200)),
        photo(5, "Soninho de anjo"),
        photo(9, "Primeiro banho", "primeiro banho", 9, (1200, 800)),
    ]
    m1 = [
        photo(35, "Olhar curioso", shape=(800, 1200)),
        photo(36, "Mãozinhas", shape=(800, 1200)),
        photo(38, "Colinho", shape=(1000, 1000)),
        photo(40, "Bocejo"),
        photo(41, "Sorriso <b>novo</b> & lindo"),
    ]
    m3 = [
        photo(95, "Primeiro sorriso!", "primeiro sorriso", 10),
        photo(97, "Brincando", shape=(1200, 800)),
        photo(98, "Passeio", shape=(1200, 800)),
    ]
    sections = [
        AlbumSection(
            "Recém-nascido",
            "Recém-nascido",
            "Os primeiros dias foram feitos de colo, cheirinho e muito amor.",
            [
                PageLayout("hero", [nb[0]], nb[0].caption),
                PageLayout("split_2", [nb[1], nb[1]], None),
                PageLayout("hero", [nb[2]], nb[2].caption),
            ],
        ),
        AlbumSection(
            "Com 1 Mês",
            "1 Mês",
            "Cada dia, uma descoberta nova.",
            [PageLayout("grid_4", m1[:4], None), PageLayout("hero", [m1[4]], m1[4].caption)],
        ),
        AlbumSection(
            "Com 3 Meses",
            "3 Meses",
            "Veio o primeiro sorriso e ganhou o mundo.",
            [PageLayout("hero", [m3[0]], m3[0].caption), PageLayout("collage", m3, None)],
        ),
    ]
    return AlbumModel(
        "Helena",
        BIRTH,
        sections,
        cover_image=nb[0],
        intro_text="Querida Helena,\nEste álbum guarda os seus primeiros meses de vida.",
    )


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "sample.pdf"
    theme = sys.argv[2] if len(sys.argv) > 2 else "pastel_blue"
    fmt = sys.argv[3] if len(sys.argv) > 3 else "square_30"
    with tempfile.TemporaryDirectory() as tmp:
        render(build_sample(Path(tmp)), out, theme=theme, page_size=fmt)
    print("ok:", out)
