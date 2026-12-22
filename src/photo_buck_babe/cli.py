"""Interface de linha de comando (T-037, T-039, T-040)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import click

from . import __version__
from .album_config import AlbumConfig, load_album_config, parse_birth_date, validate
from .config import Settings, load_settings
from .drive_auth import get_credentials
from .drive_connector import DriveConnector
from .exceptions import PhotoBuckError
from .gemini_analyzer import GeminiAnalyzer
from .logging_setup import setup_logging
from .pdf_themes import PAGE_SIZES, THEMES
from .pipeline import PREVIEW_PHOTOS, run_pipeline

logger = logging.getLogger(__name__)


# Fábricas isoladas para os testes poderem trocá-las por falsos.
def _make_connector(settings: Settings) -> DriveConnector:
    return DriveConnector.from_settings(settings)


def _make_analyzer(settings: Settings) -> GeminiAnalyzer:
    return GeminiAnalyzer.from_settings(settings)


def _birth_param(ctx, param, value):
    if value is None:
        return None
    try:
        return parse_birth_date(value)
    except PhotoBuckError as exc:
        raise click.BadParameter(str(exc)) from exc


@click.group()
@click.version_option(__version__, prog_name="photo-buck-babe")
@click.option("-v", "--verbose", is_flag=True, help="Mostra logs detalhados (DEBUG).")
@click.pass_context
def cli(ctx: click.Context, verbose: bool) -> None:
    """Gera álbuns de fotos de bebê em PDF a partir de uma pasta do Google Drive."""
    try:
        settings = load_settings()
    except PhotoBuckError as exc:
        raise click.ClickException(str(exc)) from exc
    setup_logging("DEBUG" if verbose else settings.log_level, settings.log_file)
    ctx.obj = settings


@cli.command()
@click.pass_obj
def auth(settings: Settings) -> None:
    """Autoriza o acesso ao Google Drive (abre o navegador na primeira vez)."""
    get_credentials(settings.drive_credentials_path, settings.drive_token_path)
    click.echo(f"Autenticado. Token salvo em {settings.drive_token_path}")


@cli.command()
@click.argument("folder_id")
@click.option(
    "--dest",
    type=click.Path(path_type=Path),
    default=None,
    help="Pasta de destino (padrão: <cache>/images/<folder_id>).",
)
@click.option("--force-download", is_flag=True, help="Baixa de novo mesmo com cache.")
@click.pass_obj
def download(settings: Settings, folder_id: str, dest: Path | None, force_download: bool) -> None:
    """Baixa as imagens de uma pasta do Drive."""
    dest = dest or settings.cache_dir / "images" / folder_id
    paths = _make_connector(settings).download_folder(folder_id, dest, force=force_download)
    click.echo(f"{len(paths)} foto(s) em {dest}")


@cli.command()
@click.option(
    "--config", "config_file", type=click.Path(path_type=Path), help="Arquivo YAML/JSON do álbum."
)
@click.option("--folder-id", help="ID da pasta do Google Drive.")
@click.option("--name", "baby_name", help="Nome do bebê.")
@click.option("--birth", callback=_birth_param, help="Data de nascimento (AAAA-MM-DD).")
@click.option(
    "--output", type=click.Path(path_type=Path), help="PDF de saída (padrão: output/album.pdf)."
)
@click.option("--theme", type=click.Choice(sorted(THEMES)), help="Tema de cores.")
@click.option("--page-size", type=click.Choice(sorted(PAGE_SIZES)), help="Formato da página.")
@click.option("--title", help="Subtítulo da capa.")
@click.option("--max-images", type=click.IntRange(min=1), help="Limite de fotos no álbum.")
@click.option("--fonts-dir", type=click.Path(path_type=Path, exists=True, file_okay=False))
@click.option("--no-timeline", is_flag=True, help="Não inclui a página de marcos.")
@click.option(
    "--preview", is_flag=True, help=f"Usa só {PREVIEW_PHOTOS} fotos, para um teste rápido."
)
@click.option("--force-download", is_flag=True, help="Baixa de novo mesmo com cache.")
@click.option("--reanalyze", is_flag=True, help="Refaz a análise do Gemini mesmo com cache.")
@click.pass_obj
def build(
    settings: Settings,
    config_file,
    folder_id,
    baby_name,
    birth,
    output,
    theme,
    page_size,
    title,
    max_images,
    fonts_dir,
    no_timeline,
    preview,
    force_download,
    reanalyze,
) -> None:
    """Gera o álbum PDF completo. Opções de linha de comando prevalecem sobre o arquivo."""
    try:
        cfg: AlbumConfig = load_album_config(config_file).merged(
            folder_id=folder_id,
            baby_name=baby_name,
            birth_date=birth,
            output=output,
            theme=theme,
            page_size=page_size,
            title=title,
            max_images=max_images,
            fonts_dir=fonts_dir,
            include_timeline=False if no_timeline else None,
        )
        validate(cfg)
        cfg.require("folder_id", "baby_name", "birth_date")
        out = cfg.output or Path("output") / ("album-preview.pdf" if preview else "album.pdf")
        analyzer = _make_analyzer(settings)  # primeiro: falha cedo se faltar a chave do Gemini
        result = run_pipeline(
            connector=_make_connector(settings),
            analyzer=analyzer,
            folder_id=cfg.folder_id,
            baby_name=cfg.baby_name,
            birth_date=cfg.birth_date,
            output=out,
            cache_dir=settings.cache_dir,
            theme=cfg.resolve_theme(),
            page_size=cfg.page_size,
            subtitle=cfg.title,
            include_timeline=cfg.include_timeline,
            fonts_dir=cfg.fonts_dir,
            max_images=cfg.max_images or settings.max_images_per_album,
            preview=preview,
            force_download=force_download,
            reanalyze=reanalyze,
        )
    except PhotoBuckError as exc:
        logger.debug("Falha no build", exc_info=True)
        raise click.ClickException(str(exc)) from exc

    click.echo(f"Álbum gerado: {result.output}")
    click.echo(
        f"  {result.in_album} fotos no álbum ({result.listed} na pasta, "
        f"{result.downloaded} baixadas, {result.analyzed} analisadas pela IA)"
    )
    if result.skipped:
        click.echo(
            f"  {len(result.skipped)} ignorada(s): {', '.join(result.skipped[:5])}"
            + (" ..." if len(result.skipped) > 5 else "")
        )


def main() -> None:
    cli(prog_name="photo-buck-babe")


if __name__ == "__main__":
    sys.exit(main())
