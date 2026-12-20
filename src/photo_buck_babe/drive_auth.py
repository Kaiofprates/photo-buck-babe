"""Autenticação OAuth2 com o Google Drive (somente leitura)."""

from __future__ import annotations

import logging
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from .exceptions import GoogleDriveError

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def get_credentials(credentials_path: Path, token_path: Path) -> Credentials:
    """Devolve credenciais válidas, renovando o token ou abrindo o navegador se preciso."""
    creds: Credentials | None = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            logger.info("Renovando token do Google Drive")
            creds.refresh(Request())
            _save(creds, token_path)
            return creds
        except RefreshError:
            logger.warning("Refresh token inválido; refazendo o consentimento")

    if not credentials_path.exists():
        raise GoogleDriveError(
            f"Arquivo de credenciais não encontrado: {credentials_path}. "
            "Veja docs/SETUP.md para gerar o credentials.json."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
    creds = flow.run_local_server(port=0)
    _save(creds, token_path)
    return creds


def _save(creds: Credentials, token_path: Path) -> None:
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    token_path.chmod(0o600)
