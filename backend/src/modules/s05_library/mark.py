"""The student's code, drawn by the server inside the picture of a page (D123, D282).

The page on the screen carries the code too, and there whoever takes the picture's address gets a clean page. This one
leaves with the picture. It stands at the edges alone, where the page prints nothing, because nothing of ours may lie
over the lesson. So a picture whose edges are cut has lost it: it names the one who shares a page as it came.
"""

import zlib
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from os import cpu_count
from typing import TYPE_CHECKING, Any

from anyio import CapacityLimiter, to_thread

from .versions import ServedImage, accepts

if TYPE_CHECKING:
    from PIL.Image import Image

DRAWING = CapacityLimiter(cpu_count() or 1)
"""One drawing keeps a processor busy for about a tenth of a second. More at once would only make each of them late."""
STYLE = "k1"
"""Part of the ETag: change it whenever the drawing changes."""
READABLE_WIDTH = 400
"""In pixels. On a narrower picture neither the page's words nor the code can be read."""
LETTERS = 0.013
"""The height of the code, of the page's width."""
INK = 60
"""Out of 255: seen by whoever looks for it."""


@dataclass(frozen=True)
class MarkedImage:
    content: bytes
    media_type: str


def etag_of(image: ServedImage, code: str) -> str:
    """Of this student's picture: the code is no secret to them, it is on their screen."""
    return f'"{image.etag.strip(chr(34))}.{STYLE}-{_digits(code)}"'


async def draw(image: ServedImage, code: str, page: int, accept: str) -> MarkedImage:
    return await to_thread.run_sync(_draw, image, _digits(code), page, accepts(accept, "image/webp"), limiter=DRAWING)


def _digits(code: str) -> str:
    """Without the letter before them, which is the same in every code and would need a font with Arabic."""
    return code.rpartition("-")[2]


@lru_cache(maxsize=8)
def _font(size: int) -> Any:
    from PIL import ImageFont  # noqa: PLC0415

    return ImageFont.load_default(size)


def _draw(image: ServedImage, digits: str, page: int, webp: bool) -> MarkedImage:
    from PIL import Image  # noqa: PLC0415

    with Image.open(image.file) as opened:
        drawn = opened.convert("RGB")
    width, height = drawn.size
    stamp = _stamp(digits, max(round(width * LETTERS), 8))
    side = stamp.transpose(Image.Transpose.ROTATE_90)
    # Another place on every page, so that one patch does not cover them all.
    along = (zlib.crc32(f"{digits}:{page}".encode()) % 60 + 20) / 100
    for one, place in (
        (stamp, (round((width - stamp.width) * along), height - stamp.height)),
        (side, (0, round((height - side.height) * along))),
        (side, (width - side.width, round((height - side.height) * (1 - along)))),
    ):
        _lay(drawn, one, place)

    content = BytesIO()
    if webp:
        drawn.save(content, "WEBP", quality=92, method=2)
        return MarkedImage(content.getvalue(), "image/webp")
    drawn.save(content, "JPEG", quality=92, subsampling=0)

    return MarkedImage(content.getvalue(), "image/jpeg")


def _stamp(digits: str, size: int) -> "Image":
    """The code as a mask, no larger than its own ink."""
    from PIL import Image, ImageDraw  # noqa: PLC0415

    font = _font(size)
    left, top, right, bottom = (round(one) for one in font.getbbox(digits))
    mask = Image.new("L", (right - left + 2, bottom - top + 2))
    ImageDraw.Draw(mask).text((1 - left, 1 - top), digits, fill=INK, font=font)

    return mask


def _lay(page: "Image", stamp: "Image", place: tuple[int, int]) -> None:
    """Dark on a light edge and light on a dark one."""
    from PIL import ImageStat  # noqa: PLC0415

    x, y = place
    box = (x, y, x + stamp.width, y + stamp.height)
    light = ImageStat.Stat(page.crop(box).convert("L")).mean[0] > 127  # noqa: PLR2004
    page.paste((0, 0, 0) if light else (255, 255, 255), box, stamp)
