#!/usr/bin/env python3
"""Pull the pre-rendered dashboard PNG and push it to the e-ink panel.

Only redraws when the server says the image changed (HTTP 304 otherwise),
so the panel isn't flashed needlessly. Designed to run from a systemd timer.

Needs: python3-pil (apt) and Waveshare's `waveshare_epd` package on PYTHONPATH.
"""

import argparse
import io
import logging
import sys
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

log = logging.getLogger("dashboard-client")


def fetch(url: str, state_dir: Path, timeout: float) -> Image.Image | None:
    """Return the new image, or None if unchanged since the last run."""
    stamp = state_dir / "last_modified"
    req = urllib.request.Request(url)
    if stamp.exists():
        req.add_header("If-Modified-Since", stamp.read_text().strip())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
            last_modified = resp.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None
        raise

    image = Image.open(io.BytesIO(payload))
    image.load()
    # Save state only after a successful decode; display() runs next.
    (state_dir / "dashboard.png").write_bytes(payload)
    if last_modified:
        stamp.write_text(last_modified)
    return image


def display(image: Image.Image, driver: str, rotate: int) -> None:
    import importlib

    epd_module = importlib.import_module(f"waveshare_epd.{driver}")
    epd = epd_module.EPD()
    if rotate:
        image = image.rotate(rotate, expand=True)
    if image.size != (epd.width, epd.height):
        log.warning("image is %s, panel is %sx%s; resizing", image.size, epd.width, epd.height)
        image = image.resize((epd.width, epd.height))
    try:
        epd.init()
        epd.display(epd.getbuffer(image.convert("1")))
    finally:
        epd.sleep()  # never leave the panel powered: it can damage e-ink


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url", help="e.g. http://dashboard.lan:8080/dashboard.png")
    p.add_argument("--state-dir", type=Path, default=Path("/var/lib/dashboard-client"))
    p.add_argument("--driver", default="epd4in26", help="waveshare_epd module name")
    p.add_argument("--rotate", type=int, default=0, choices=[0, 90, 180, 270])
    p.add_argument("--timeout", type=float, default=20)
    p.add_argument("--force", action="store_true", help="redraw even if unchanged")
    p.add_argument("--dry-run", action="store_true", help="fetch only; don't touch the panel")
    args = p.parse_args()

    args.state_dir.mkdir(parents=True, exist_ok=True)
    if args.force:
        (args.state_dir / "last_modified").unlink(missing_ok=True)

    try:
        image = fetch(args.url, args.state_dir, args.timeout)
    except (urllib.error.URLError, OSError) as e:
        log.error("fetch failed, keeping current screen: %s", e)
        return 1

    if image is None:
        log.info("unchanged")
        return 0
    if args.dry_run:
        log.info("new image %s (dry run, not displayed)", image.size)
        return 0
    display(image, args.driver, args.rotate)
    log.info("displayed new image")
    return 0


if __name__ == "__main__":
    sys.exit(main())
