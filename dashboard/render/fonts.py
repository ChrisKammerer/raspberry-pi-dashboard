from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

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
