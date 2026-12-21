import random
import zlib
from datetime import datetime, timedelta, timezone

from PIL import Image

from photo_buck_babe.exceptions import GeminiError
from photo_buck_babe.models import AnalyzedImage
from photo_buck_babe.timeline_builder import (
    build_album,
    dhash,
    group_by_period,
    layout_pages,
    select_best,
    sort_chronologically,
)

UTC = timezone.utc
BIRTH = datetime(2023, 1, 10, tzinfo=UTC)


def noise_image(path, seed, brightness=0):
    rnd = random.Random(seed)
    im = Image.new("L", (32, 32))
    im.putdata([min(255, rnd.randrange(0, 200) + brightness) for _ in range(32 * 32)])
    im.convert("RGB").save(path)
    return str(path)


def mk(tmp_path, name, when, quality=6, milestone=None, seed=None, brightness=0, caption="legenda"):
    path = noise_image(
        tmp_path / f"{name}.jpg",
        seed if seed is not None else zlib.crc32(name.encode()),
        brightness,
    )
    return AnalyzedImage(
        file_path=path,
        drive_id=name,
        date_taken=when,
        width=32,
        height=32,
        caption=caption,
        quality_score=quality,
        milestone=milestone,
    )


def day(n, hour=12):
    return BIRTH + timedelta(days=n, hours=hour - 0)


def test_sort_with_ties_is_deterministic(tmp_path):
    t = day(1)
    a, b, c = (mk(tmp_path, n, t, seed=i) for i, n in enumerate("abc"))
    expected = sorted([a, b, c], key=lambda i: i.file_path)
    for perm in ([a, b, c], [c, b, a], [b, c, a]):
        assert sort_chronologically(perm) == expected  # empate resolvido pelo caminho


def test_group_by_period(tmp_path):
    imgs = [
        mk(tmp_path, "m2", day(65), seed=1),
        mk(tmp_path, "pre", BIRTH - timedelta(days=30), seed=2),
        mk(tmp_path, "nb", day(3), seed=3),
        mk(tmp_path, "m1", day(40), seed=4),
    ]
    assert list(group_by_period(imgs, BIRTH)) == [-1, 0, 1, 2]


def test_dhash_detects_near_duplicates(tmp_path):
    a = noise_image(tmp_path / "a.jpg", 1)
    b = noise_image(tmp_path / "b.jpg", 1, brightness=8)  # mesma cena, exposição diferente
    c = noise_image(tmp_path / "c.jpg", 99)
    assert bin(dhash(a) ^ dhash(b)).count("1") <= 5
    assert bin(dhash(a) ^ dhash(c)).count("1") > 5
    assert dhash(str(tmp_path / "nao_existe.jpg")) is None


def test_select_drops_duplicates_keeping_best(tmp_path):
    low = mk(tmp_path, "low", day(1, 10), quality=5, seed=1)
    high = mk(tmp_path, "high", day(1, 11), quality=8, seed=1, brightness=8)
    other = mk(tmp_path, "other", day(1, 12), quality=6, seed=50)
    out = select_best([low, high, other], max_count=10)
    assert [i.drive_id for i in out] == ["high", "other"]


def test_select_drops_blurry_but_keeps_milestones(tmp_path):
    blurry = mk(tmp_path, "blur", day(1), quality=2, seed=1)
    ms = mk(tmp_path, "ms", day(2), quality=2, milestone="primeiro sorriso", seed=2)
    assert [i.drive_id for i in select_best([blurry, ms], max_count=5)] == ["ms"]


def test_select_respects_limit_and_chronology(tmp_path):
    imgs = [mk(tmp_path, f"i{n}", day(n), quality=q, seed=n) for n, q in enumerate([5, 9, 7, 6, 8])]
    out = select_best(imgs, max_count=3)
    assert [i.drive_id for i in out] == ["i1", "i2", "i4"]


def test_layout_pages_keeps_order_and_makes_heroes(tmp_path):
    imgs = [mk(tmp_path, f"p{n}", day(n), quality=9 if n == 3 else 6, seed=n) for n in range(7)]
    pages = layout_pages(imgs)
    assert [(p.layout_type, [i.drive_id for i in p.images]) for p in pages] == [
        ("collage", ["p0", "p1", "p2"]),
        ("hero", ["p3"]),
        ("collage", ["p4", "p5", "p6"]),
    ]
    assert pages[1].page_text == "legenda"
    five = [imgs[0], imgs[1], imgs[2], imgs[4], imgs[5]]  # sem destaque: 4 + 1
    assert [p.layout_type for p in layout_pages(five)] == ["grid_4", "hero"]
    assert layout_pages([]) == []


class FakeAnalyzer:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def generate_section_intro(self, period, highlights, baby_name):
        self.calls.append((period, highlights, baby_name))
        if self.fail:
            raise GeminiError("fora do ar")
        return f"Texto de {period}"


def test_build_album_end_to_end(tmp_path):
    imgs = [
        mk(tmp_path, "nb1", day(2), quality=7, seed=1),
        mk(tmp_path, "nb2", day(4), quality=9, seed=2, milestone="primeiro banho"),
        mk(tmp_path, "m1", day(40), quality=6, seed=3),
        mk(tmp_path, "m1b", day(41), quality=5, seed=4),
    ]
    an = FakeAnalyzer()
    album = build_album("Ana", BIRTH, imgs, an)
    assert [s.title for s in album.sections] == ["Recém-nascido", "Com 1 Mês"]
    assert album.sections[0].intro_text == "Texto de Recém-nascido"
    assert album.cover_image.drive_id == "nb2"  # melhor foto (marco) do período mais antigo
    assert album.intro_text == "Texto de nossa jornada até aqui"
    assert ("Recém-nascido", ["primeiro banho"], "Ana") in an.calls
    assert sum(len(p.images) for s in album.sections for p in s.pages) == 4


def test_build_album_without_analyzer_or_when_it_fails(tmp_path):
    imgs = [mk(tmp_path, "a", day(2), seed=1)]
    assert build_album("Ana", BIRTH, imgs).sections[0].intro_text == ""
    assert build_album("Ana", BIRTH, imgs, FakeAnalyzer(fail=True)).sections[0].intro_text == ""


def test_build_album_global_limit_drops_worst(tmp_path):
    imgs = [
        mk(tmp_path, f"i{n}", day(n * 35), quality=q, seed=n) for n, q in enumerate([9, 5, 8, 4, 7])
    ]
    album = build_album("Ana", BIRTH, imgs, max_images=3)
    kept = {i.drive_id for s in album.sections for p in s.pages for i in p.images}
    assert kept == {"i0", "i2", "i4"}


def test_build_album_empty():
    album = build_album("Ana", BIRTH, [])
    assert album.sections == [] and album.cover_image is None


def test_only_pre_birth_photos(tmp_path):
    imgs = [mk(tmp_path, "g", BIRTH - timedelta(days=20), seed=1)]
    album = build_album("Ana", BIRTH, imgs)
    assert album.sections[0].title == "Antes do nascimento" and album.cover_image is not None
