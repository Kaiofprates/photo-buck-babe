from datetime import datetime, timezone

import pytest
from PIL import ExifTags, Image

from photo_buck_babe.exceptions import MetadataError
from photo_buck_babe.metadata_extractor import extract_exif, extract_gps


def make_jpeg(path, size=(40, 30), date=None, offset=None, gps=None, orientation=None, model=None):
    exif = Image.Exif()
    sub = {}
    if date:
        sub[ExifTags.Base.DateTimeOriginal] = date
    if offset:
        sub[ExifTags.Base.OffsetTimeOriginal] = offset
    if sub:
        exif[ExifTags.IFD.Exif] = sub
    if gps:
        exif[ExifTags.IFD.GPSInfo] = gps
    if orientation:
        exif[ExifTags.Base.Orientation] = orientation
    if model:
        exif[ExifTags.Base.Make] = "Google"
        exif[ExifTags.Base.Model] = model
    Image.new("RGB", size, (10, 20, 30)).save(path, "JPEG", exif=exif)
    return path


GPS_SP = {
    ExifTags.GPS.GPSLatitudeRef: "S",
    ExifTags.GPS.GPSLatitude: (23.0, 33.0, 0.0),
    ExifTags.GPS.GPSLongitudeRef: "W",
    ExifTags.GPS.GPSLongitude: (46.0, 38.0, 0.0),
}


def test_full_exif(tmp_path):
    p = make_jpeg(
        tmp_path / "a.jpg", date="2023:05:10 12:00:00", offset="-03:00", gps=GPS_SP, model="Pixel 7"
    )
    info = extract_exif(p, drive_id="a", geocoder=lambda la, lo: "São Paulo, SP")
    assert info.date_taken == datetime(2023, 5, 10, 15, tzinfo=timezone.utc)
    assert info.date_source == "exif"
    assert info.latitude == pytest.approx(-23.55, abs=0.01)
    assert info.longitude == pytest.approx(-46.633, abs=0.01)
    assert info.location == "São Paulo, SP"
    assert info.camera == "Google Pixel 7"
    assert (info.width, info.height, info.format) == (40, 30, "JPEG")


def test_no_geocoder_means_no_network_and_no_location(tmp_path):
    info = extract_exif(make_jpeg(tmp_path / "a.jpg", date="2023:05:10 12:00:00", gps=GPS_SP))
    assert info.latitude is not None and info.location is None


def test_geocoder_failure_is_not_fatal(tmp_path):
    def boom(la, lo):
        raise RuntimeError("offline")

    info = extract_exif(
        make_jpeg(tmp_path / "a.jpg", date="2023:05:10 12:00:00", gps=GPS_SP), geocoder=boom
    )
    assert info.location is None


def test_orientation_swaps_dimensions(tmp_path):
    p = make_jpeg(tmp_path / "a.jpg", size=(40, 30), date="2023:05:10 12:00:00", orientation=6)
    info = extract_exif(p)
    assert (info.width, info.height) == (30, 40)


def test_filename_fallback_strips_drive_id_prefix(tmp_path):
    # O ID do Drive contém dígitos que poderiam parecer uma data se não fossem removidos.
    p = make_jpeg(tmp_path / "20200101abc_IMG_20230510_101112.jpg")
    info = extract_exif(p, drive_id="20200101abc")
    assert info.date_source == "filename"
    assert info.date_taken == datetime(2023, 5, 10, 10, 11, 12, tzinfo=timezone.utc)


def test_drive_fallback_and_epoch_exif_rejected(tmp_path):
    p = make_jpeg(tmp_path / "x_foto.jpg", date="1970:01:01 00:00:00")
    info = extract_exif(p, drive_id="x", drive_modified="2023-06-01T10:00:00.000Z")
    assert info.date_source == "drive"


def test_no_date_raises(tmp_path):
    with pytest.raises(MetadataError):
        extract_exif(make_jpeg(tmp_path / "foto.jpg"))


def test_not_an_image_raises(tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(b"nao sou imagem")
    with pytest.raises(MetadataError):
        extract_exif(p)


def test_gps_zero_and_garbage_ignored():
    zero = {
        **GPS_SP,
        ExifTags.GPS.GPSLatitude: (0.0, 0.0, 0.0),
        ExifTags.GPS.GPSLongitude: (0.0, 0.0, 0.0),
    }
    assert extract_gps(zero) is None
    assert extract_gps({ExifTags.GPS.GPSLatitude: "lixo"}) is None
    assert extract_gps({}) is None
