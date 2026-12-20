"""Conector do Google Drive: listagem, download com cache/retry e filtro de imagens."""

from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload
from tqdm import tqdm

from .config import Settings
from .drive_auth import get_credentials
from .exceptions import GoogleDriveError

logger = logging.getLogger(__name__)

SUPPORTED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/heic",
    "image/heif",
}
HEIC_MIME_TYPES = {"image/heic", "image/heif"}
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
LIST_FIELDS = "nextPageToken, files(id, name, mimeType, size, md5Checksum, createdTime, modifiedTime)"


@dataclass(frozen=True)
class DriveFile:
    id: str
    name: str
    mime_type: str
    size: int | None = None
    md5: str | None = None
    created_time: str | None = None
    modified_time: str | None = None

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "DriveFile":
        size = raw.get("size")
        return cls(
            id=raw["id"],
            name=raw["name"],
            mime_type=raw["mimeType"],
            size=int(size) if size is not None else None,
            md5=raw.get("md5Checksum"),
            created_time=raw.get("createdTime"),
            modified_time=raw.get("modifiedTime"),
        )

    @property
    def is_heic(self) -> bool:
        return self.mime_type in HEIC_MIME_TYPES


def is_supported(file: DriveFile) -> bool:
    """Filtro do lado do cliente: só JPEG, PNG e HEIC/HEIF."""
    return file.mime_type in SUPPORTED_MIME_TYPES


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w.\-]", "_", name)


class DriveConnector:
    def __init__(
        self,
        service: Any,
        *,
        max_retries: int = 4,
        backoff_base: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._service = service
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._sleep = sleep

    @classmethod
    def from_settings(cls, settings: Settings) -> "DriveConnector":
        creds = get_credentials(settings.drive_credentials_path, settings.drive_token_path)
        service = build("drive", "v3", credentials=creds, cache_discovery=False)
        return cls(service)

    # ---- retry ---------------------------------------------------------
    def _with_retry(self, action: Callable[[], Any], what: str) -> Any:
        for attempt in range(self._max_retries + 1):
            try:
                return action()
            except HttpError as exc:
                status = getattr(exc.resp, "status", None)
                if status not in RETRYABLE_STATUS or attempt == self._max_retries:
                    raise GoogleDriveError(f"{what}: HTTP {status}") from exc
                reason = f"HTTP {status}"
            except (OSError, TimeoutError) as exc:
                if attempt == self._max_retries:
                    raise GoogleDriveError(f"{what}: {exc}") from exc
                reason = str(exc)
            delay = self._backoff_base * (2**attempt)
            logger.warning("%s falhou (%s); tentativa %d em %.1fs", what, reason, attempt + 2, delay)
            self._sleep(delay)
        raise AssertionError("inalcançável")  # pragma: no cover

    # ---- listagem ------------------------------------------------------
    def list_images(self, folder_id: str) -> list[DriveFile]:
        """Lista imagens suportadas da pasta (com paginação)."""
        if not re.fullmatch(r"[\w\-]+", folder_id):
            raise GoogleDriveError(f"ID de pasta inválido: {folder_id!r}")
        query = f"'{folder_id}' in parents and mimeType contains 'image/' and trashed = false"
        files: list[DriveFile] = []
        page_token: str | None = None
        while True:
            request = self._service.files().list(
                q=query,
                fields=LIST_FIELDS,
                pageSize=100,
                pageToken=page_token,
                orderBy="createdTime",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            response = self._with_retry(request.execute, "Listagem do Drive")
            files.extend(DriveFile.from_api(f) for f in response.get("files", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                break

        supported = [f for f in files if is_supported(f)]
        ignored = len(files) - len(supported)
        if ignored:
            logger.info("%d arquivo(s) ignorado(s) por formato não suportado", ignored)
        return supported

    # ---- download ------------------------------------------------------
    def _local_path(self, file: DriveFile, dest_dir: Path) -> Path:
        # Prefixo com o ID evita colisão entre arquivos de mesmo nome.
        name = _safe_name(file.name)
        path = dest_dir / f"{file.id}_{name}"
        return path.with_suffix(".jpg") if file.is_heic else path

    def _download_raw(self, file: DriveFile, target: Path) -> None:
        part = target.with_name(target.name + ".part")

        def run() -> None:
            request = self._service.files().get_media(fileId=file.id, supportsAllDrives=True)
            with part.open("wb") as fh:
                downloader = MediaIoBaseDownload(fh, request)
                done = False
                while not done:
                    _, done = downloader.next_chunk()

        try:
            self._with_retry(run, f"Download de {file.name}")
            if file.md5 and _md5(part) != file.md5:
                raise GoogleDriveError(f"Checksum divergente em {file.name}")
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)

    def download_file(self, file: DriveFile, dest_dir: Path, *, force: bool = False) -> Path:
        """Baixa um arquivo (convertendo HEIC para JPG). Reaproveita o cache salvo."""
        dest_dir.mkdir(parents=True, exist_ok=True)
        final = self._local_path(file, dest_dir)
        if final.exists() and not force:
            logger.debug("Cache hit: %s", final.name)
            return final

        if file.is_heic:
            raw = dest_dir / f"{file.id}_{_safe_name(file.name)}"
            self._download_raw(file, raw)
            try:
                convert_heic_to_jpg(raw, final)
            finally:
                raw.unlink(missing_ok=True)
        else:
            self._download_raw(file, final)
        return final

    def download_folder(self, folder_id: str, dest_dir: str | Path, *, force: bool = False) -> list[str]:
        """Contrato do SDD: baixa todas as imagens da pasta e devolve os caminhos locais."""
        dest = Path(dest_dir)
        files = self.list_images(folder_id)
        paths: list[str] = []
        failed: list[str] = []
        for file in tqdm(files, desc="Baixando fotos", unit="foto"):
            try:
                paths.append(str(self.download_file(file, dest, force=force)))
            except GoogleDriveError as exc:
                logger.error("Pulando %s: %s", file.name, exc)
                failed.append(file.name)
        if failed:
            logger.warning("%d foto(s) falharam: %s", len(failed), ", ".join(failed))
        return paths


def _md5(path: Path) -> str:
    h = hashlib.md5()  # noqa: S324 - checksum de integridade, não segurança
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def convert_heic_to_jpg(src: Path, dst: Path, quality: int = 92) -> None:
    """Converte HEIC/HEIF em JPEG preservando EXIF e orientação."""
    try:
        from PIL import Image
        from pillow_heif import register_heif_opener
    except ImportError as exc:
        raise GoogleDriveError("pillow-heif é necessário para converter HEIC") from exc
    register_heif_opener()
    try:
        with Image.open(src) as img:
            exif = img.info.get("exif")
            rgb = img.convert("RGB")
            kwargs: dict[str, Any] = {"quality": quality}
            if exif:
                kwargs["exif"] = exif
            rgb.save(dst, "JPEG", **kwargs)
    except Exception as exc:  # noqa: BLE001 - formatos corrompidos variam
        dst.unlink(missing_ok=True)
        raise GoogleDriveError(f"Falha ao converter {src.name}: {exc}") from exc
