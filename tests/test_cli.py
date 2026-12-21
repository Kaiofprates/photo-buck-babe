from pathlib import Path

import pytest
from click.testing import CliRunner
from conftest import FakeAnalyzer, FakeConnector

from photo_buck_babe import cli as cli_mod
from photo_buck_babe.exceptions import GoogleDriveError


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("LOG_FILE", "")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(cli_mod, "_make_connector", lambda s: FakeConnector())
    monkeypatch.setattr(cli_mod, "_make_analyzer", lambda s: FakeAnalyzer())
    return CliRunner()


def invoke(runner, *args):
    return runner.invoke(cli_mod.cli, list(args), prog_name="photo-buck-babe")


def test_build_with_options(runner, tmp_path):
    r = invoke(
        runner,
        "build",
        "--folder-id",
        "pasta",
        "--name",
        "Ana",
        "--birth",
        "2023-01-10",
        "--output",
        "o.pdf",
        "--theme",
        "cream",
        "--page-size",
        "a4",
    )
    assert r.exit_code == 0, r.output
    assert "Álbum gerado: o.pdf" in r.output and Path("o.pdf").read_bytes().startswith(b"%PDF")


def test_build_with_config_file_and_cli_override(runner):
    Path("a.yaml").write_text(
        "baby_name: Ana\nbirth_date: 2023-01-10\nfolder_id: pasta\noutput: do_arquivo.pdf\n"
    )
    r = invoke(runner, "build", "--config", "a.yaml", "--output", "da_cli.pdf", "--page-size", "a4")
    assert r.exit_code == 0, r.output
    assert Path("da_cli.pdf").exists() and not Path("do_arquivo.pdf").exists()


def test_preview_default_output_name(runner):
    r = invoke(
        runner,
        "build",
        "--folder-id",
        "pasta",
        "--name",
        "Ana",
        "--birth",
        "2023-01-10",
        "--preview",
        "--page-size",
        "a4",
    )
    assert r.exit_code == 0, r.output
    assert Path("output/album-preview.pdf").exists()


def test_missing_required_options_gives_clean_error(runner):
    r = invoke(runner, "build", "--name", "Ana")
    assert r.exit_code == 1 and "Faltando: folder_id, birth_date" in r.output
    assert "Traceback" not in r.output


@pytest.mark.parametrize(
    "args",
    [
        ["--birth", "10/01/2023"],
        ["--theme", "neon"],
        ["--page-size", "a0"],
        ["--max-images", "0"],
    ],
)
def test_invalid_options_rejected(runner, args):
    r = invoke(runner, "build", "--folder-id", "p", "--name", "Ana", "--birth", "2023-01-10", *args)
    assert r.exit_code == 2


def test_domain_errors_become_clean_messages(runner, monkeypatch):
    class Broken(FakeConnector):
        def list_images(self, folder_id):
            raise GoogleDriveError("HTTP 404")

    monkeypatch.setattr(cli_mod, "_make_connector", lambda s: Broken())
    r = invoke(runner, "build", "--folder-id", "p", "--name", "Ana", "--birth", "2023-01-10")
    assert r.exit_code == 1 and "Error: HTTP 404" in r.output and "Traceback" not in r.output


def test_download_command(runner):
    r = invoke(runner, "download", "pasta", "--dest", "fotos")
    assert r.exit_code == 0 and "40 foto(s) em fotos" in r.output
    assert len(list(Path("fotos").glob("*.jpg"))) == 40


def test_auth_command(runner, monkeypatch):
    called = []
    monkeypatch.setattr(cli_mod, "get_credentials", lambda c, t: called.append((c, t)))
    r = invoke(runner, "auth")
    assert r.exit_code == 0 and called and "Autenticado" in r.output


def test_help_and_version(runner):
    assert "build" in invoke(runner, "--help").output
    assert invoke(runner, "--version").output.startswith("photo-buck-babe")


def test_missing_gemini_key_fails_before_touching_drive(runner, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(cli_mod, "_make_analyzer", cli_mod.GeminiAnalyzer.from_settings)  # a real
    touched = []
    monkeypatch.setattr(cli_mod, "_make_connector", lambda s: touched.append(1))
    r = invoke(runner, "build", "--folder-id", "p", "--name", "Ana", "--birth", "2023-01-10")
    assert r.exit_code == 1 and "GEMINI_API_KEY" in r.output and not touched
