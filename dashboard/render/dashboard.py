"""Draw one Dashboard into a 1-bit image sized for its e-ink panel."""

from datetime import date, datetime, timedelta, timezone

from PIL import Image, ImageDraw

from dashboard.cache import get_cache
from dashboard.models import Dashboard, Message
from dashboard.render.fonts import drawable, font

BLACK, WHITE = 0, 1
MARGIN = 16
HEADER_H = 56
STALE_GRACE = timedelta(hours=1)


# ---------------------------------------------------------------- helpers


def _split_long_word(draw, word: str, fnt, width: int) -> list[str]:
    """Hard-break a word (e.g. a URL) that is wider than a whole line."""
    pieces, piece = [], ""
    for ch in word:
        if piece and draw.textlength(piece + ch, font=fnt) > width:
            pieces.append(piece)
            piece = ""
        piece += ch
    return pieces + [piece] if piece else pieces


def _wrap(draw: ImageDraw.ImageDraw, text: str, fnt, width: int, max_lines: int) -> list[str]:
    words = []
    for word in text.split():
        if draw.textlength(word, font=fnt) > width:
            words.extend(_split_long_word(draw, word, fnt, width))
        else:
            words.append(word)

    lines, line, used = [], "", 0
    for word in words:
        candidate = f"{line} {word}".strip()
        if draw.textlength(candidate, font=fnt) <= width:
            line = candidate
            used += 1
            continue
        lines.append(line)
        if len(lines) == max_lines:
            break
        line = word
        used += 1
    else:
        if line:
            lines.append(line)

    if used < len(words) and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=fnt) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return lines


def _fit(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> str:
    lines = _wrap(draw, text, fnt, width, 1) if text else []
    return lines[0] if lines else ""


def _section_title(draw, x, y, text, width: int = 360) -> int:
    f = font(16, bold=True)
    draw.text((x, y), _fit(draw, text.upper(), f, width), font=f, fill=BLACK)
    return y + 24


def _hour_label(value: str) -> str:
    # weatherapi hourly "time" is already local to the location: "2026-05-23 13:00"
    return datetime.strptime(value, "%Y-%m-%d %H:%M").strftime("%-I %p")


def _deg(value) -> str:
    return f"{round(float(value))}°"


def _placeholder(draw, x, y, text) -> int:
    draw.text((x, y), text, font=font(20), fill=BLACK)
    return y + 30


# --------------------------------------------------------------- sections


def _draw_header(draw, width, now: datetime, updated: datetime | None, stale: list[str]):
    draw.rectangle((0, 0, width, HEADER_H), fill=BLACK)
    draw.text((MARGIN, 10), now.strftime("%A, %B %-d"), font=font(30, bold=True), fill=WHITE)

    parts = []
    if updated:
        parts.append("Updated " + updated.astimezone(now.tzinfo).strftime("%-I:%M %p"))
    if stale:
        parts.append("stale: " + ", ".join(stale))
    if parts:
        status = "  ·  ".join(parts)
        f = font(16)
        draw.text((width - MARGIN - draw.textlength(status, font=f), 22), status, font=f, fill=WHITE)


def _draw_weather(draw, x, y, w, weather: dict | None, place: str, has_location: bool) -> int:
    y = _section_title(draw, x, y, f"Weather · {place}" if place else "Weather", w)
    if not has_location:
        return _placeholder(draw, x, y, "Set a location")
    if not weather:
        return _placeholder(draw, x, y, "Waiting for data")
    current, hourly = weather["current"], weather["hourly"]

    temp = _deg(current["temp"])
    big, cond_f, small = font(64, bold=True), font(22, bold=True), font(16)
    draw.text((x, y - 6), temp, font=big, fill=BLACK)
    tx = x + draw.textlength(temp, font=big) + 16
    draw.text((tx, y + 6), _fit(draw, current["condition"], cond_f, x + w - tx), font=cond_f, fill=BLACK)
    details = f"Wind {round(current['wind_speed'])} mph · {current['humidity']}% RH"
    draw.text((tx, y + 38), _fit(draw, details, small, x + w - tx), font=small, fill=BLACK)
    y += 80

    row_b, row = font(18, bold=True), font(18)
    for hour in hourly[:3]:
        draw.text((x, y), _hour_label(hour["time"]), font=row_b, fill=BLACK)
        draw.text((x + 70, y), _fit(draw, hour["condition"], row, w - 140), font=row, fill=BLACK)
        t = _deg(hour["temp"])
        draw.text((x + w - draw.textlength(t, font=row_b), y), t, font=row_b, fill=BLACK)
        y += 26
    return y


def _draw_game(draw, x, y, w, game: dict | None) -> int:
    y = _section_title(draw, x, y, "Cubs", w)
    if not game:
        return _placeholder(draw, x, y, "No data")
    big = font(24, bold=True)
    draw.text((x, y), game["status"], font=big, fill=BLACK)
    if game.get("score"):
        draw.text((x + w - draw.textlength(game["score"], font=big), y), game["score"], font=big, fill=BLACK)
    y += 32
    records = (
        f"{game['away_record']} vs {game['home_record']}"
        if game.get("away_record") and game.get("home_record") else ""
    )
    extra = "  ·  ".join(p for p in (game.get("time"), records) if p)
    if extra:
        draw.text((x, y), _fit(draw, extra, font(16), w), font=font(16), fill=BLACK)
        y += 22
    return y


def _draw_message(draw, x, y, w, y_max, message: Message | None, tz) -> int:
    y = _section_title(draw, x, y, "Message", w)
    if message is None:
        return _placeholder(draw, x, y, "No messages")
    meta_f = font(16, bold=True)
    sender = drawable(message.sender.first_name or message.sender.get_username(), meta_f)
    sent = message.created_at.astimezone(tz).strftime("%a %-I:%M %p")
    body = drawable(message.body, font(18)) or "(emoji only, can't show on this screen)"
    draw.text((x, y), _fit(draw, f"From {sender} · {sent}", meta_f, w), font=meta_f, fill=BLACK)
    y += 28
    # Largest font at which the whole message fits; truncate only at the smallest.
    for size in (30, 26, 22, 18):
        fnt, line_h = font(size), size + 6
        lines = _wrap(draw, body, fnt, w, max(1, (y_max - y) // line_h))
        if not lines or not lines[-1].endswith("…"):
            break
    for line in lines:
        draw.text((x, y), line, font=fnt, fill=BLACK)
        y += line_h
    return y


def _event_label(event, today: date, tz) -> tuple[str, str]:
    start = event["start_time"]
    if "T" in start:
        dt = datetime.fromisoformat(start).astimezone(tz)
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
    y = _section_title(draw, x, y, "Upcoming", w)
    upcoming = [e for e in (events or []) if not _event_is_over(e, now)]
    if not upcoming:
        return _placeholder(draw, x, y, "Nothing scheduled")
    for event in upcoming:
        if y + 48 > y_max:
            break
        day_str, time_str = _event_label(event, now.date(), now.tzinfo)
        draw.text((x, y), f"{day_str}  {time_str}".strip(), font=font(16, bold=True), fill=BLACK)
        draw.text((x, y + 20), _fit(draw, event["summary"] or "(no title)", font(20), w), font=font(20), fill=BLACK)
        y += 52
    return y


def _draw_wotd(draw, x, y, w, wotd: dict | None) -> int:
    y = _section_title(draw, x, y, "Word of the day", w)
    if not wotd or not wotd.get("word"):
        return _placeholder(draw, x, y, "No data")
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


def render_image(dashboard: Dashboard, now: datetime | None = None) -> Image.Image:
    tz = dashboard.tz
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    width, height = dashboard.width, dashboard.height

    sources = {
        "weather": get_cache(dashboard.weather_cache_key),
        "sports": get_cache("game-score"),
        "wotd": get_cache("wotd"),
        "calendar": get_cache("calendar_events") if dashboard.show_calendar else None,
    }
    present = {name: entry for name, entry in sources.items() if entry}
    data = {name: entry.data for name, entry in present.items()}
    updated = max((e.updated_at for e in present.values()), default=None)
    stale = [n for n, e in present.items() if e.expires_at and e.expires_at + STALE_GRACE < now]

    img = Image.new("1", (width, height), WHITE)
    draw = ImageDraw.Draw(img)
    draw.fontmode = "1"  # no anti-aliasing: crisp on e-ink

    _draw_header(draw, width, now, updated, stale)

    col_split = width * 9 // 20
    wotd_top = height - 120
    top = HEADER_H + 12
    left_w = col_split - 2 * MARGIN
    right_x = col_split + MARGIN
    right_w = width - right_x - MARGIN
    right_bottom = wotd_top - 12
    place = dashboard.location_name.split(",")[0] if dashboard.location_name else ""

    # Left column: weather, then the game
    y = _draw_weather(draw, MARGIN, top, left_w, data.get("weather"), place, dashboard.has_location)
    draw.line((MARGIN, y + 6, col_split - MARGIN, y + 6), fill=BLACK, width=2)
    _draw_game(draw, MARGIN, y + 16, left_w, data.get("sports"))

    # Right column: latest message (+ calendar below it when enabled)
    draw.line((col_split, top, col_split, right_bottom), fill=BLACK, width=2)
    message = dashboard.latest_message()
    if dashboard.show_calendar:
        split = top + (right_bottom - top) // 2
        _draw_message(draw, right_x, top, right_w, split - 8, message, tz)
        draw.line((right_x, split, width - MARGIN, split), fill=BLACK, width=1)
        _draw_calendar(draw, right_x, split + 8, right_w, right_bottom, data.get("calendar"), now)
    else:
        _draw_message(draw, right_x, top, right_w, right_bottom, message, tz)

    # Bottom strip: word of the day
    draw.line((MARGIN, wotd_top - 4, width - MARGIN, wotd_top - 4), fill=BLACK, width=2)
    _draw_wotd(draw, MARGIN, wotd_top + 4, width - 2 * MARGIN, data.get("wotd"))
    return img
