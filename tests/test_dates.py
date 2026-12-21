from datetime import datetime, timezone

import pytest

from photo_buck_babe import dates

UTC = timezone.utc


def test_parse_exif_datetime_with_offset():
    dt = dates.parse_exif_datetime("2023:05:10 12:00:00", "-03:00")
    assert dt == datetime(2023, 5, 10, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize("bad", [None, "", "0000:00:00 00:00:00", "lixo"])
def test_parse_exif_datetime_invalid(bad):
    assert dates.parse_exif_datetime(bad) is None


@pytest.mark.parametrize(
    "name,expected",
    [
        ("IMG_20230510_123456.jpg", datetime(2023, 5, 10, 12, 34, 56, tzinfo=UTC)),
        ("IMG-20230510-WA0001.jpg", datetime(2023, 5, 10, tzinfo=UTC)),
        ("2023-05-10 12.30.45.jpg", datetime(2023, 5, 10, 12, 30, 45, tzinfo=UTC)),
        ("foto_bebe.jpg", None),
        ("IMG_20231345_000000.jpg", None),  # mês/dia impossíveis
    ],
)
def test_parse_filename_date(name, expected):
    assert dates.parse_filename_date(name) == expected


def test_is_valid_date_rejects_epoch_and_future():
    assert not dates.is_valid_date(datetime(1970, 1, 1))
    assert not dates.is_valid_date(datetime(2999, 1, 1))
    assert dates.is_valid_date(datetime(2023, 5, 10))


def test_resolve_priority_and_fallback(caplog):
    exif = datetime(2023, 1, 1, tzinfo=UTC)
    assert dates.resolve_date(exif, "IMG_20230510.jpg") == (exif, "exif")
    got = dates.resolve_date(None, "IMG_20230510_101010.jpg", "2024-01-01T00:00:00Z")
    assert got[1] == "filename"
    got = dates.resolve_date(datetime(1970, 1, 1), "foto.jpg", "2024-01-01T00:00:00.000Z")
    assert got == (datetime(2024, 1, 1, tzinfo=UTC), "drive")
    assert "usando drive" in caplog.text
    assert dates.resolve_date(None, "foto.jpg") is None


def test_age_months_and_labels():
    birth = datetime(2023, 1, 31, tzinfo=UTC)

    def f(d):
        return dates.age_label(birth, datetime(*d, tzinfo=UTC))

    assert f((2023, 1, 20)) == "Antes do nascimento"
    assert f((2023, 2, 15)) == "Recém-nascido"
    assert f((2023, 3, 31)) == "2 Meses"
    assert f((2023, 2, 28)) == "Recém-nascido"  # dia 28 < 31: ainda não fez 1 mês
    assert f((2024, 2, 28)) == "1 Ano"
    assert f((2024, 5, 31)) == "1 Ano e 4 Meses"


def test_format_age():
    birth = datetime(2023, 1, 10, tzinfo=UTC)

    def f(*d):
        return dates.format_age(birth, datetime(*d, tzinfo=UTC))

    assert f(2023, 1, 10) == "0 dias"
    assert f(2023, 1, 11) == "1 dia"
    assert f(2023, 1, 24) == "2 semanas"
    assert f(2023, 4, 24) == "3 meses e 2 semanas"
    assert f(2023, 2, 10) == "1 mês"
    assert f(2022, 1, 1) == "antes do nascimento"
    assert (
        dates.format_age(datetime(2023, 1, 31, tzinfo=UTC), datetime(2023, 3, 31, tzinfo=UTC))
        == "2 meses"
    )
