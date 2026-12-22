import json
from datetime import datetime, timezone

import pytest

from photo_buck_babe.album_config import AlbumConfig, load_album_config, parse_birth_date
from photo_buck_babe.exceptions import ConfigError
from photo_buck_babe.pdf_themes import THEMES, Theme


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_load_yaml_with_unquoted_date(tmp_path):
    p = write(
        tmp_path, "a.yaml", "baby_name: Ana\nbirth_date: 2023-01-10\ntheme: cream\nmax_images: 50\n"
    )
    cfg = load_album_config(p)
    assert cfg.baby_name == "Ana" and cfg.theme == "cream" and cfg.max_images == 50
    assert cfg.birth_date == datetime(2023, 1, 10, tzinfo=timezone.utc)


def test_load_json(tmp_path):
    p = write(
        tmp_path,
        "a.json",
        json.dumps({"baby_name": "Ana", "birth_date": "2023-01-10", "output": "x/y.pdf"}),
    )
    assert str(load_album_config(p).output) == "x/y.pdf"


def test_example_file_in_repo_is_valid():
    from pathlib import Path

    cfg = load_album_config(Path(__file__).parent.parent / "config" / "album.example.yaml")
    assert cfg.baby_name == "Helena" and cfg.theme == "pastel_pink"


@pytest.mark.parametrize(
    "text",
    [
        "baby_name: [",  # YAML quebrado
        "- só\n- lista",  # não é mapa
        "nome_errado: x",  # chave desconhecida (erro de digitação)
        "theme: neon",
        "page_size: a0",
        "birth_date: ontem",
        "birth_date: 2999-01-01",
        "colors: {accent: vermelho}",
        "colors: {accent: '#fff; } body{display:none'}",  # tentativa de injetar CSS
        "colors: {foo: '#ffffff'}",
        "max_images: 0",
    ],
)
def test_invalid_configs(tmp_path, text):
    with pytest.raises(ConfigError):
        load_album_config(write(tmp_path, "a.yaml", text))


def test_missing_file_and_none(tmp_path):
    with pytest.raises(ConfigError):
        load_album_config(tmp_path / "nao.yaml")
    assert load_album_config(None) == AlbumConfig()


def test_merge_cli_overrides_file_but_ignores_none():
    cfg = AlbumConfig(baby_name="Ana", theme="cream").merged(theme="pastel_pink", baby_name=None)
    assert cfg.baby_name == "Ana" and cfg.theme == "pastel_pink"


def test_custom_colors_resolve_to_theme(tmp_path):
    cfg = load_album_config(
        write(tmp_path, "a.yaml", "theme: cream\ncolors: {accent: '#112233'}\n")
    )
    theme = cfg.resolve_theme()
    assert (
        isinstance(theme, Theme)
        and theme.accent == "#112233"
        and theme.bg == THEMES["cream"].bg
    )
    assert load_album_config(None).resolve_theme() == "pastel_blue"


def test_require_lists_missing():
    with pytest.raises(ConfigError, match="baby_name"):
        AlbumConfig().require("baby_name")


def test_parse_birth_date():
    assert parse_birth_date("2023-01-10").year == 2023
    with pytest.raises(ConfigError):
        parse_birth_date("10/01/2023")
