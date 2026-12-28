"""Settings for the library."""

from pathlib import Path

from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config, project_root


class LibrarySettings(BaseSettings):
    """Where the original page images are kept. The default is ignored by git."""

    LIBRARY_STORAGE_DIR: Path = Path(config("LIBRARY_STORAGE_DIR", cast=str, default=f"{project_root}/data/library"))
