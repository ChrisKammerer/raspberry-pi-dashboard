"""Operations shared by the admin, management commands and the future web UI."""

import hashlib
import io
import logging
import os
import tempfile
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from dashboard.models import Dashboard, Message
from dashboard.render.dashboard import render_image

log = logging.getLogger(__name__)


def _write_atomic(path: Path, payload: bytes) -> None:
    """Write via rename so a Pi never downloads a half-written PNG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".render-", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def render_dashboard(dashboard: Dashboard, force: bool = False) -> bool:
    """Render to disk. Returns True if the image changed.

    `rendered_at` only moves when the pixels change, and the image view serves
    it as Last-Modified, so Pis redraw only for real changes.
    """
    buf = io.BytesIO()
    render_image(dashboard).save(buf, format="PNG", optimize=True)
    payload = buf.getvalue()
    digest = hashlib.sha256(payload).hexdigest()

    path = dashboard.image_path
    if not force and digest == dashboard.image_hash and path.exists():
        return False
    _write_atomic(path, payload)
    now = timezone.now()
    # .update() skips save(): no post_save re-render loop, no updated_at bump.
    Dashboard.objects.filter(pk=dashboard.pk).update(image_hash=digest, rendered_at=now)
    dashboard.image_hash, dashboard.rendered_at = digest, now
    log.info("Rendered %s", dashboard)
    return True


def render_all(force: bool = False) -> int:
    changed = 0
    for dashboard in Dashboard.objects.select_related("owner"):
        try:
            changed += render_dashboard(dashboard, force=force)
        except Exception:
            log.exception("Rendering %s failed", dashboard)
    return changed


def render_soon(dashboard_id: int) -> None:
    """Re-render after the current transaction commits; never breaks the caller."""

    def _run():
        try:
            dashboard = Dashboard.objects.select_related("owner").get(pk=dashboard_id)
            render_dashboard(dashboard)
        except Dashboard.DoesNotExist:
            pass
        except Exception:
            log.exception("Re-render of dashboard %s failed", dashboard_id)

    transaction.on_commit(_run)


def send_message(sender, recipient, body: str) -> Message:
    message = Message(sender=sender, recipient=recipient, body=body.strip())
    message.full_clean()
    message.save()  # post_save re-renders the recipient's dashboard
    return message
