"""Original page images on disk, each named by the SHA-256 of its bytes and never changed."""

import hashlib
import os
import struct
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_END = b"IEND\xaeB`\x82"


@dataclass(frozen=True)
class PageImage:
    """A PNG as it was given, and what its header says of it."""

    content: bytes
    sha256: str
    width: int
    height: int

    @property
    def file(self) -> str:
        """Its place under the storage directory."""
        return f"pages/{self.sha256[:2]}/{self.sha256}.png"


def read_png(path: Path) -> PageImage:
    """Read a page image.

    Raises:
        ValueError: The file is not a whole PNG.
    """
    content = path.read_bytes()
    if not content.startswith(PNG_SIGNATURE) or content[12:16] != b"IHDR" or not content.endswith(PNG_END):
        raise ValueError(f"{path.name} is not a whole PNG file")

    width, height = struct.unpack(">II", content[16:24])

    return PageImage(content, hashlib.sha256(content).hexdigest(), width, height)


def store_image(root: Path, image: PageImage) -> None:
    """Put the image in its place, unless the same bytes are already there.

    Written beside the target and renamed, so a reader never meets half a file.
    """
    target = root / image.file
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == image.sha256:
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as partial:
        partial.write(image.content)
        partial.flush()
        os.fsync(partial.fileno())
    # A temporary file is private to its owner; the API may run as another user than the loader.
    os.chmod(partial.name, 0o644)
    os.replace(partial.name, target)
