"""Teste ponta a ponta REAL: Drive + Gemini + PDF. Gasta quota da API do Gemini.

Só roda se E2E_FOLDER_ID estiver definido (uma pasta de teste com poucas fotos).

    E2E_FOLDER_ID=<id> E2E_BIRTH=2023-01-01 pytest tests/e2e -s

Pré-requisitos: credentials.json + token.json (photo-buck-babe auth) e GEMINI_API_KEY.
"""

import os
from pathlib import Path

import pytest

pytest.importorskip("pypdf")
from pypdf import PdfReader

from photo_buck_babe.album_config import parse_birth_date
from photo_buck_babe.config import load_settings
from photo_buck_babe.drive_connector import DriveConnector
from photo_buck_babe.gemini_analyzer import GeminiAnalyzer
from photo_buck_babe.pipeline import run_pipeline

pytestmark = pytest.mark.skipif(
    not os.getenv("E2E_FOLDER_ID"), reason="defina E2E_FOLDER_ID para rodar o E2E real"
)


def test_real_pipeline_generates_valid_pdf(tmp_path):
    settings = load_settings()
    result = run_pipeline(
        connector=DriveConnector.from_settings(settings),
        analyzer=GeminiAnalyzer.from_settings(settings),
        folder_id=os.environ["E2E_FOLDER_ID"],
        baby_name="Teste",
        birth_date=parse_birth_date(os.getenv("E2E_BIRTH", "2023-01-01")),
        output=tmp_path / "e2e.pdf",
        cache_dir=tmp_path / "cache",
        page_size="a4",
        preview=True,  # no máximo 10 fotos: barato e rápido
        show_progress=False,
    )
    reader = PdfReader(str(result.output))
    # capa + contracapa + pelo menos uma seção (separador + uma página de fotos)
    assert len(reader.pages) >= 4
    assert result.in_album >= 1 and result.analyzed >= 1
    print(f"\nE2E ok: {len(reader.pages)} páginas, {result.in_album} fotos, PDF em {result.output}")
    keep = os.getenv("E2E_KEEP")
    if keep:
        Path(keep).write_bytes(result.output.read_bytes())
