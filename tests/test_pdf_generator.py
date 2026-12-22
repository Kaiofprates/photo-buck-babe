from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest.importorskip("weasyprint")
import importlib.util

from weasyprint import HTML

from photo_buck_babe import pdf_generator as pg
from photo_buck_babe.exceptions import ConfigError, PDFGenerationError
from photo_buck_babe.models import AlbumModel, PageLayout
from photo_buck_babe.pdf_themes import get_page_size, get_theme

_spec = importlib.util.spec_from_file_location(
    "make_sample_album", Path(__file__).parent.parent / "scripts" / "make_sample_album.py"
)
sample = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sample)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def page_count(album, tmp_path, **kw):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    store = pg.ImageStore(work)
    doc = pg.build_html(
        album,
        store,
        theme=get_theme("pastel_blue"),
        size=get_page_size("square_30"),
        generated_on=NOW,
        **kw,
    )
    return len(HTML(string=doc, base_url=str(work)).render().pages), doc


@pytest.fixture
def album(tmp_path):
    work = tmp_path / "photos"
    work.mkdir()
    return sample.build_sample(work)


def test_render_creates_pdf_with_expected_pages(album, tmp_path):
    out = tmp_path / "sub" / "album.pdf"
    assert pg.render(album, out, generated_on=NOW) is True
    assert out.read_bytes().startswith(b"%PDF")
    # capa, carta, 3 separadores, 7 páginas de fotos, marcos, contracapa
    n, _ = page_count(album, tmp_path)
    assert n == 14


def test_timeline_can_be_disabled(album, tmp_path):
    n, _ = page_count(album, tmp_path, include_timeline=False)
    assert n == 13


def test_user_and_ai_text_is_escaped(album, tmp_path):
    album.baby_name = "<script>alert(1)</script>"
    album.sections[0].intro_text = '"><img src=x onerror=alert(1)>'
    _, doc = page_count(album, tmp_path)
    assert "<script>" not in doc and "<img src=x" not in doc
    assert "&lt;script&gt;" in doc


def test_empty_album_rejected(tmp_path):
    with pytest.raises(PDFGenerationError):
        pg.render(AlbumModel("Ana", NOW), tmp_path / "x.pdf")
    assert not (tmp_path / "x.pdf").exists()


def test_unknown_theme_and_size(album, tmp_path):
    with pytest.raises(ConfigError):
        get_theme("neon")
    with pytest.raises(ConfigError):
        pg.render(album, tmp_path / "x.pdf", page_size="a0")
    assert not (tmp_path / "x.pdf").exists()


def test_missing_photo_is_skipped_not_fatal(album, tmp_path):
    for p in album.sections[1].pages[0].images[:2]:
        Path(p.file_path).unlink()
    out = tmp_path / "a.pdf"
    assert pg.render(album, out, generated_on=NOW)  # grade de 4 vira grade de 2


def test_page_with_no_readable_photo_disappears(album, tmp_path):
    hero = album.sections[2].pages[0]
    Path(hero.images[0].file_path).unlink()
    store = pg.ImageStore(tmp_path)
    assert pg.photo_page(store, hero) is None


@pytest.mark.parametrize("size", ["a4", "a4_landscape", "square_30", "square_21"])
@pytest.mark.parametrize("theme", ["pastel_blue", "pastel_pink", "pastel_green", "cream"])
def test_all_themes_and_sizes_render(album, tmp_path, size, theme):
    assert pg.render(
        album, tmp_path / f"{theme}-{size}.pdf", theme=theme, page_size=size, generated_on=NOW
    )


def test_split_orientation(tmp_path, album):
    store = pg.ImageStore(tmp_path)
    portrait = [
        i for s in album.sections for p in s.pages for i in p.images if i.drive_id in ("p1", "p4")
    ]
    html_p = pg.photo_page(store, PageLayout("split_2", portrait[:2], None))
    assert "split-row" in html_p
    land = [
        i for s in album.sections for p in s.pages for i in p.images if i.drive_id in ("p3", "p10")
    ]
    assert "split-col" in pg.photo_page(store, PageLayout("split_2", land[:2], None))


def test_fonts_dir_generates_font_face(tmp_path):
    (tmp_path / "Dancing.ttf").write_bytes(b"x")
    css = pg.build_css(get_theme("cream"), 210, 297, fonts_dir=tmp_path)
    assert '@font-face { font-family: "Dancing"' in css
    assert "font-face" not in pg.build_css(get_theme("cream"), 210, 297)


def test_rendered_pdf_has_expected_pages_and_size(album, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    out = tmp_path / "a.pdf"
    pg.render(album, out, page_size="a4", generated_on=NOW)
    reader = pypdf.PdfReader(str(out))
    assert len(reader.pages) == 14
    w, h = (float(x) for x in reader.pages[0].mediabox[2:])
    assert (round(w / 72 * 25.4), round(h / 72 * 25.4)) == (210, 297)


def test_timeline_includes_thumbnails_and_age_badges(album, tmp_path):
    _, doc = page_count(album, tmp_path)
    assert 'class="tl-spine"' in doc
    assert 'class="tl-thumb"' in doc
    assert 'class="tl-age-badge"' in doc


def test_divider_avoids_repeating_title_and_age_period(album):
    # Recém-nascido tem title == age_period; só deve mostrar "Capítulo 01" no eyebrow.
    html_nb = pg.divider_page(album.sections[0], chapter_index=1)
    assert "Capítulo 01" in html_nb
    assert "Capítulo 01  ·  Recém-nascido" not in html_nb
    # Com 1 Mês tem age_period distinto ("1 Mês"), então aparece no eyebrow.
    html_m1 = pg.divider_page(album.sections[1], chapter_index=2)
    assert "Capítulo 02  ·  1 Mês" in html_m1
