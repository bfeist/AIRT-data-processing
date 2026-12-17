"""Render an identified flight-plan scan without assuming a page sequence or journal."""

import io
from pathlib import Path

from PIL import Image

SIZES = (('full', None), ('medium', 640), ('thumbnail', 120))


def render(source: Path, long_side: int | None) -> tuple[bytes, int, int]:
    image = Image.open(source)
    image.load()
    image = image.convert('L')
    if long_side and max(image.size) > long_side:
        scale = long_side / max(image.size)
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                             Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, format='PNG', optimize=True)
    return out.getvalue(), image.width, image.height
