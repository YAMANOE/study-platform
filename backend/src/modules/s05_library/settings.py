"""Settings for the library."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config, project_root


class LibrarySettings(BaseSettings):
    """Where the original page images are kept (ignored by git by default), how they are served, and how fast."""

    LIBRARY_STORAGE_DIR: Path = Path(config("LIBRARY_STORAGE_DIR", cast=str, default=f"{project_root}/data/library"))
    LIBRARY_PAGE_IMAGES: Literal["webp-exact", "webp-q92", "avif-q80", "original"] = config(
        "LIBRARY_PAGE_IMAGES", default="webp-exact"
    )  # type: ignore[assignment]
    """One of ``versions.SERVED``. ``original`` serves the stored PNG to everyone."""
    LIBRARY_SCRIPTURE_BOOKS: tuple[str, ...] = config(
        "LIBRARY_SCRIPTURE_BOOKS", default="IS11_SE1,AR11_SE1,JH11_SE1", cast=lambda said: tuple(filter(None, said.split(",")))
    )
    """Books whose pages print verses and hadiths. They are checked more closely, and load only with a record that somebody
    other than their reader read every page again (``load.REREAD``). No program can prove such a page clean."""
    READING_RATE_LIMIT_LIMIT: int = config("READING_RATE_LIMIT_LIMIT", default=240, cast=int)
    """Pages, and images, one student may ask for in a period: about twice the fastest turning measured, 128 a minute."""
    READING_RATE_LIMIT_PERIOD: int = config("READING_RATE_LIMIT_PERIOD", default=60, cast=int)
    LIBRARY_PAGES_A_DAY: int = Field(default=config("LIBRARY_PAGES_A_DAY", default=600, cast=int), ge=1)
    """Different pages one student may open in a day (D282). The same page again costs nothing."""
