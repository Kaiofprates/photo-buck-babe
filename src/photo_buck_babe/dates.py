"""Normalização, validação e fallback de datas (T-012, T-013) e idade do bebê."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

MIN_VALID_DATE = datetime(1990, 1, 1, tzinfo=timezone.utc)

# IMG_20230510_123456, 20230510-123456, 2023-05-10 12.30.45, IMG-20230510-WA0001 (só data)
_FILENAME_RE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})[-_.]?(\d{2})[-_.]?(\d{2})"
    r"(?:[-_. T]?(\d{2})[-_.:]?(\d{2})[-_.:]?(\d{2}))?(?!\d)"
)


def to_utc(dt: datetime, default_tz: timezone = timezone.utc) -> datetime:
    """Datas sem fuso são tratadas como `default_tz`; o resultado é sempre UTC."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(timezone.utc)


def is_valid_date(dt: datetime | None, now: datetime | None = None) -> bool:
    """Rejeita datas anteriores a 1990 (inclui 1970/epoch) ou no futuro."""
    if dt is None:
        return False
    now = now or datetime.now(timezone.utc)
    dt = to_utc(dt)
    return MIN_VALID_DATE <= dt <= now + timedelta(days=1)


def parse_exif_datetime(value: str | bytes | None, offset: str | None = None) -> datetime | None:
    """Converte 'YYYY:MM:DD HH:MM:SS' (+ offset opcional '+02:00') em datetime UTC."""
    if not value:
        return None
    if isinstance(value, bytes):
        value = value.decode("ascii", errors="ignore")
    try:
        naive = datetime.strptime(value.strip().rstrip("\x00"), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    tz = timezone.utc
    if offset:
        m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", offset.strip().rstrip("\x00"))
        if m:
            delta = timedelta(hours=int(m[2]), minutes=int(m[3]))
            tz = timezone(delta if m[1] == "+" else -delta)
    return to_utc(naive, tz)


def parse_filename_date(name: str) -> datetime | None:
    m = _FILENAME_RE.search(name)
    if not m:
        return None
    y, mo, d, h, mi, s = (int(g) if g else 0 for g in m.groups())
    try:
        return datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return to_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def resolve_date(
    exif_date: datetime | None,
    filename: str,
    drive_modified: str | None = None,
    drive_created: str | None = None,
) -> tuple[datetime, str] | None:
    """Heurística: EXIF > nome do arquivo > data do Drive. Devolve (data, origem)."""
    candidates: list[tuple[str, datetime | None]] = [
        ("exif", exif_date),
        ("filename", parse_filename_date(filename)),
        # No upload o Drive costuma preservar a data de modificação original.
        ("drive", parse_iso(drive_modified)),
        ("drive", parse_iso(drive_created)),
    ]
    for source, dt in candidates:
        if is_valid_date(dt):
            if source != "exif":
                logger.warning("%s: sem data EXIF válida; usando %s (%s)", filename, source, dt)
            return to_utc(dt), source
    return None


# ---- idade do bebê --------------------------------------------------------
def age_in_months(birth: datetime, when: datetime) -> int:
    """Meses completos desde o nascimento; negativo se a foto é anterior ao nascimento."""
    birth, when = to_utc(birth), to_utc(when)
    months = (when.year - birth.year) * 12 + (when.month - birth.month)
    if when.day < birth.day:
        months -= 1
    return months


def age_label(birth: datetime, when: datetime) -> str:
    months = age_in_months(birth, when)
    if months < 0:
        return "Antes do nascimento"
    if months == 0:
        return "Recém-nascido"
    if months < 12:
        return f"{months} {'Mês' if months == 1 else 'Meses'}"
    years, rest = divmod(months, 12)
    label = f"{years} {'Ano' if years == 1 else 'Anos'}"
    if rest:
        label += f" e {rest} {'Mês' if rest == 1 else 'Meses'}"
    return label


def format_age(birth: datetime, when: datetime) -> str:
    """Idade exata em linguagem natural, ex.: '3 meses e 2 semanas' (T-019)."""
    birth, when = to_utc(birth), to_utc(when)
    if when < birth:
        return "antes do nascimento"
    months = age_in_months(birth, when)
    # Início do mês-idade corrente, para contar as semanas restantes.
    y, m = divmod(birth.month - 1 + months, 12)
    try:
        anchor = birth.replace(year=birth.year + y, month=m + 1)
    except ValueError:  # ex.: nascido dia 31 e mês de destino tem 30 dias
        anchor = birth.replace(year=birth.year + y, month=m + 1, day=28)
    weeks = (when - anchor).days // 7
    if months == 0:
        if weeks == 0:
            days = (when - birth).days
            return f"{days} {'dia' if days == 1 else 'dias'}"
        return f"{weeks} {'semana' if weeks == 1 else 'semanas'}"
    parts = [f"{months} {'mês' if months == 1 else 'meses'}"]
    if weeks:
        parts.append(f"{weeks} {'semana' if weeks == 1 else 'semanas'}")
    return " e ".join(parts)
