"""Extração de metadados EXIF das imagens (T-011, T-014, T-015)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PIL import ExifTags, Image, UnidentifiedImageError

from .dates import parse_exif_datetime, resolve_date
from .exceptions import MetadataError
from .models import ImageInfo

logger = logging.getLogger(__name__)

# Orientações EXIF que giram a imagem 90°: largura e altura trocam.
_ROTATED = {5, 6, 7, 8}

Geocoder = Callable[[float, float], str | None]


def _gps_to_decimal(values, ref) -> float | None:
    try:
        deg, minutes, seconds = (float(v) for v in values)
    except (TypeError, ValueError):
        return None
    result = deg + minutes / 60 + seconds / 3600
    if isinstance(ref, bytes):
        ref = ref.decode(errors="ignore")
    return -result if ref in ("S", "W") else result


def extract_gps(gps_ifd: dict) -> tuple[float, float] | None:
    """Converte o IFD de GPS do EXIF em (latitude, longitude) decimais."""
    try:
        lat = _gps_to_decimal(
            gps_ifd[ExifTags.GPS.GPSLatitude], gps_ifd.get(ExifTags.GPS.GPSLatitudeRef)
        )
        lon = _gps_to_decimal(
            gps_ifd[ExifTags.GPS.GPSLongitude], gps_ifd.get(ExifTags.GPS.GPSLongitudeRef)
        )
    except KeyError:
        return None
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    if lat == 0 and lon == 0:  # câmeras sem fix gravam 0,0
        return None
    return lat, lon


def extract_exif(
    file_path: str | Path,
    *,
    drive_id: str = "",
    drive_modified: str | None = None,
    drive_created: str | None = None,
    geocoder: Geocoder | None = None,
) -> ImageInfo:
    """Lê EXIF e devolve um ImageInfo. Levanta MetadataError se não houver data utilizável.

    `geocoder` é opcional: recebe (lat, lon) e devolve o nome do local. Nenhum serviço
    externo é chamado por padrão, para não enviar a localização das fotos a terceiros.
    """
    path = Path(file_path)
    try:
        with Image.open(path) as img:
            width, height = img.size
            fmt = img.format
            exif = img.getexif()
            exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
            gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
    except (UnidentifiedImageError, OSError) as exc:
        raise MetadataError(f"Não foi possível ler {path.name}: {exc}") from exc

    if exif.get(ExifTags.Base.Orientation) in _ROTATED:
        width, height = height, width

    exif_date = parse_exif_datetime(
        exif_ifd.get(ExifTags.Base.DateTimeOriginal) or exif.get(ExifTags.Base.DateTime),
        exif_ifd.get(ExifTags.Base.OffsetTimeOriginal),
    )

    # O download prefixa o arquivo com "<drive_id>_"; tira antes de ler a data do nome.
    name = path.name
    if drive_id and name.startswith(f"{drive_id}_"):
        name = name[len(drive_id) + 1 :]

    resolved = resolve_date(exif_date, name, drive_modified, drive_created)
    if resolved is None:
        raise MetadataError(f"{name}: nenhuma data válida (EXIF, nome ou Drive)")
    date_taken, source = resolved

    lat = lon = None
    location = None
    coords = extract_gps(gps_ifd) if gps_ifd else None
    if coords:
        lat, lon = coords
        if geocoder:
            try:
                location = geocoder(lat, lon)
            except Exception as exc:
                logger.warning("Geocoding falhou para %s: %s", name, exc)

    camera = (
        " ".join(
            str(p).strip()
            for p in (exif.get(ExifTags.Base.Make), exif.get(ExifTags.Base.Model))
            if p
        )
        or None
    )

    return ImageInfo(
        file_path=str(path),
        drive_id=drive_id,
        date_taken=date_taken,
        width=width,
        height=height,
        date_source=source,
        location=location,
        latitude=lat,
        longitude=lon,
        camera=camera,
        format=fmt,
    )
