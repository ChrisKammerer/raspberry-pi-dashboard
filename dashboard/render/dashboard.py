"""Render the cached API data into a 1-bit PNG sized for the e-ink panel.

The output file is only rewritten when the rendered image actually changes,
so its mtime doubles as a "new content" signal for the Pi (If-Modified-Since).
"""

import argparse
import hashlib
import io
import logging
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw

from dashboard import settings
from dashboard.db import get_cache, get_last_rendered_hash, init_db, set_last_rendered
from dashboard.render.fonts import font

BLACK, WHITE = 0, 1
MARGIN = 16
HEADER_H = 56

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- helpers


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _wrap(draw: ImageDraw.ImageDraw, text: str, fnt, width: int, max_lines: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if draw.textlength(candidate, font=fnt) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = word
        if len(lines) == max_lines:
            break
    if line and len(lines) < max_lines:
        lines.append(line)
    consumed = " ".join(lines)
    if len(consumed) < len(" ".join(words)) and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=fnt) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return lines


def _fit(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> str:
    return _wrap(draw, text, fnt, width, 1)[0] if text else ""


def _section_title(draw, x, y, text) -> int:
    draw.text((x, y), text.upper(), font=font(16, bold=True), fill=BLACK)
    return y + 24


def _hour_label(value: str) -> str:
    # weatherapi hourly "time" is local: "2026-05-23 13:00"
    return datetime.strptime(value, "%Y-%m-%d %H:%M").strftime("%-I %p")


def _deg(value) -> str:
    return f"{round(float(value))}°"


# --------------------------------------------------------------- sections


def _draw_header(draw, width, now: datetime, updated: datetime | None, stale: list[str]):
    draw.rectangle((0, 0, width, HEADER_H), fill=BLACK)
    draw.text((MARGIN, 10), now.strftime("%A, %B %-d"), font=font(30, bold=True), fill=WHITE)

    parts = []
    if updated:
        parts.append("Updated " + updated.astimezone(settings.TIMEZONE).strftime("%-I:%M %p"))
    if stale:
        parts.append("stale: " + ", ".join(stale))
    if parts:
        status = "  ·  ".join(parts)
        f = font(16)
        draw.text((width - MARGIN - draw.textlength(status, font=f), 22), status, font=f, fill=WHITE)


def _draw_weather(draw, x, y, w, current, hourly) -> int:
    y = _section_title(draw, x, y, "Weather")
    if not current:
        draw.text((x, y), "No data", font=font(20), fill=BLACK)
        return y + 30

    temp = _deg(current["temp"])
    big = font(64, bold=True)
    draw.text((x, y - 6), temp, font=big, fill=BLACK)
    tx = x + draw.textlength(temp, font=big) + 16
    draw.text((tx, y + 6), _fit(draw, current["condition"], font(22, bold=True), x + w - tx), font=font(22, bold=True), fill=BLACK)
    details = f"Wind {round(current['wind_speed'])} mph · {current['humidity']}% RH"
    draw.text((tx, y + 38), _fit(draw, details, font(16), x + w - tx), font=font(16), fill=BLACK)
    y += 80

    for hour in (hourly or [])[:3]:
        draw.text((x, y), _hour_label(hour["time"]), font=font(18, bold=True), fill=BLACK)
        draw.text((x + 70, y), _fit(draw, hour["condition"], font(18), w - 140), font=font(18), fill=BLACK)
        t = _deg(hour["temp"])
        draw.text((x + w - draw.textlength(t, font=font(18, bold=True)), y), t, font=font(18, bold=True), fill=BLACK)
        y += 26
    return y


def _draw_game(draw, x, y, w, game) -> int:
    y = _section_title(draw, x, y, "Cubs")
    if not game:
        draw.text((x, y), "No data", font=font(20), fill=BLACK)
        return y + 30
    draw.text((x, y), game["status"], font=font(24, bold=True), fill=BLACK)
    if game.get("score"):
        score_f = font(24, bold=True)
        draw.text((x + w - draw.textlength(game["score"], font=score_f), y), game["score"], font=score_f, fill=BLACK)
    y += 32
    extra = "  ·  ".join(
        p for p in (
            game.get("time"),
            game.get("away_record") and game.get("home_record")
            and f"{game['away_record']} vs {game['home_record']}",
        ) if p
    )
    if extra:
        draw.text((x, y), _fit(draw, extra, font(16), w), font=font(16), fill=BLACK)
        y += 22
    return y


def _event_label(event, today: date) -> tuple[str, str]:
    start = event["start_time"]
    if "T" in start:
        dt = datetime.fromisoformat(start).astimezone(settings.TIMEZONE)
        day, time_str = dt.date(), dt.strftime("%-I:%M %p")
    else:
        day, time_str = date.fromisoformat(start), ""
    if day <= today:
        day_str = "Today"
    elif day == today + timedelta(days=1):
        day_str = "Tomorrow"
    elif day < today + timedelta(days=7):
        day_str = day.strftime("%A")
    elif day.year == today.year:
        day_str = day.strftime("%a %b %-d")
    else:
        day_str = day.strftime("%a %b %-d, %Y")
    return day_str, time_str


def _event_is_over(event, now: datetime) -> bool:
    end = event.get("end_time") or event["start_time"]
    if "T" in end:
        return datetime.fromisoformat(end) <= now
    return date.fromisoformat(end) <= now.date()  # all-day end date is exclusive


def _draw_calendar(draw, x, y, w, y_max, events, now: datetime) -> int:
    y = _section_title(draw, x, y, "Upcoming")
    upcoming = [e for e in (events or []) if not _event_is_over(e, now)]
    if not upcoming:
        draw.text((x, y), "Nothing scheduled", font=font(20), fill=BLACK)
        return y + 30
    for event in upcoming:
        if y + 48 > y_max:
            break
        day_str, time_str = _event_label(event, now.date())
        label = f"{day_str}  {time_str}".strip()
        draw.text((x, y), label, font=font(16, bold=True), fill=BLACK)
        draw.text((x, y + 20), _fit(draw, event["summary"] or "(no title)", font(20), w), font=font(20), fill=BLACK)
        y += 52
    return y


def _draw_wotd(draw, x, y, w, wotd) -> int:
    y = _section_title(draw, x, y, "Word of the day")
    if not wotd or not wotd.get("word"):
        draw.text((x, y), "No data", font=font(20), fill=BLACK)
        return y + 30
    word_f = font(26, bold=True)
    draw.text((x, y), wotd["word"], font=word_f, fill=BLACK)
    if wotd.get("part_of_speech"):
        draw.text((x + draw.textlength(wotd["word"], font=word_f) + 12, y + 8), wotd["part_of_speech"], font=font(16), fill=BLACK)
    y += 34
    for line in _wrap(draw, wotd.get("definition", ""), font(18), w, 2):
        draw.text((x, y), line, font=font(18), fill=BLACK)
        y += 22
    return y


# ------------------------------------------------------------------ main


def render_image(now: datetime | None = None) -> Image.Image:
    now = (now or datetime.now(timezone.utc)).astimezone(settings.TIMEZONE)
    width, height = settings.DISPLAY_WIDTH, settings.DISPLAY_HEIGHT

    keys = ["current_weather", "hourly_weather", "game-score", "calendar_events", "wotd"]
    cache = {k: get_cache(k) for k in keys}
    data = {k: (v or {}).get("data") for k, v in cache.items()}

    updated_times = [_parse_dt(v["updated_at"]) for v in cache.values() if v]
    updated = max(updated_times) if updated_times else None
    stale_grace = timedelta(hours=1)
    labels = {"current_weather": "weather", "game-score": "sports", "calendar_events": "calendar", "wotd": "wotd"}
    stale = [
        label for key, label in labels.items()
        if cache[key] and cache[key]["expires_at"]
        and _parse_dt(cache[key]["expires_at"]) + stale_grace < now
    ]

    img = Image.new("1", (width, height), WHITE)
    draw = ImageDraw.Draw(img)
    # Drawing directly in mode "1" renders text without anti-aliasing: crisp on e-ink.
    draw.fontmode = "1"

    _draw_header(draw, width, now, updated, stale)

    col_split = width * 9 // 20
    wotd_top = height - 120
    left_w = col_split - 2 * MARGIN
    right_x = col_split + MARGIN
    right_w = width - right_x - MARGIN

    y = _draw_weather(draw, MARGIN, HEADER_H + 12, left_w, data["current_weather"], data["hourly_weather"])
    draw.line((MARGIN, y + 6, col_split - MARGIN, y + 6), fill=BLACK, width=2)
    _draw_game(draw, MARGIN, y + 16, left_w, data["game-score"])

    draw.line((col_split, HEADER_H + 12, col_split, wotd_top - 12), fill=BLACK, width=2)
    _draw_calendar(draw, right_x, HEADER_H + 12, right_w, wotd_top - 12, data["calendar_events"], now)

    draw.line((MARGIN, wotd_top - 4, width - MARGIN, wotd_top - 4), fill=BLACK, width=2)
    _draw_wotd(draw, MARGIN, wotd_top + 4, width - 2 * MARGIN, data["wotd"])
    return img


def _write_atomic(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".dashboard-", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def render(output: Path, force: bool = False) -> bool:
    """Render and write the image. Returns True if the file changed."""
    init_db()
    buf = io.BytesIO()
    render_image().save(buf, format="PNG", optimize=True)
    payload = buf.getvalue()
    digest = hashlib.sha256(payload).hexdigest()

    if not force and output.exists() and digest == get_last_rendered_hash():
        log.info("Dashboard unchanged; not rewriting %s", output)
        return False
    _write_atomic(output, payload)
    set_last_rendered(digest, datetime.now(timezone.utc))
    log.info("Wrote %s", output)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Render the dashboard PNG")
    parser.add_argument("--output", type=Path, default=settings.OUTPUT_DIR / "dashboard.png")
    parser.add_argument("--force", action="store_true", help="write even if unchanged")
    args = parser.parse_args()
    render(args.output, args.force)
