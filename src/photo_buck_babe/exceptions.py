"""Exceções customizadas do projeto."""


class PhotoBuckError(Exception):
    """Base de todas as exceções do projeto."""


class ConfigError(PhotoBuckError):
    """Configuração ausente ou inválida."""


class GoogleDriveError(PhotoBuckError):
    """Falha na comunicação ou autenticação com o Google Drive."""


class GeminiError(PhotoBuckError):
    """Falha na comunicação com a API do Gemini ou resposta inválida."""


class MetadataError(PhotoBuckError):
    """Falha ao extrair metadados de uma imagem."""


class PDFGenerationError(PhotoBuckError):
    """Falha ao gerar o PDF do álbum."""
