from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from django.conf import settings

# Debian/Ubuntu: `apt install fonts-dejavu-core`
_CANDIDATES = {
    False: [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    ],
    True: [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ],
}


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = list(_CANDIDATES[bold])
    if settings.DASHBOARD_FONT:
        override = Path(settings.DASHBOARD_FONT)
        if bold:
            candidates.insert(0, str(override.with_name(f"{override.stem}-Bold{override.suffix}")))
        candidates.insert(0 if not bold else 1, str(override))
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _glyph_pixels(fnt, ch: str) -> bytes:
    size = int(getattr(fnt, "size", 20)) * 2
    img = Image.new("1", (size, size), 0)
    ImageDraw.Draw(img).text((0, 0), ch, font=fnt, fill=1)
    return img.tobytes()


@lru_cache(maxsize=None)
def _notdef_pixels(fnt) -> bytes:
    # U+FFFF is never assigned, so it always draws the font's "missing glyph" box.
    return _glyph_pixels(fnt, "\uffff")


@lru_cache(maxsize=4096)
def _has_glyph(fnt, ch: str) -> bool:
    if ch.isspace() or ch.isascii():
        return True
    return _glyph_pixels(fnt, ch) != _notdef_pixels(fnt)


def drawable(text: str, fnt) -> str:
    """Drop characters the font can't draw (e.g. emoji) instead of showing ▯ boxes."""
    kept = "".join(ch for ch in text if _has_glyph(fnt, ch))
    return " ".join(kept.split()) if kept != text else text
