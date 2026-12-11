#!/usr/bin/env bash
# Install or update the dashboard app inside a Debian/Ubuntu LXC.
# Run as root from a checkout at /opt/dashboard:
#   git clone <repo> /opt/dashboard && /opt/dashboard/deploy/lxc/install.sh
# Re-run after `git pull` to update (migrates the database, restarts the app).
set -euo pipefail

APP_DIR=/opt/dashboard
CONF_DIR=/etc/dashboard
STATE_DIR=/var/lib/dashboard
HERE="$(cd "$(dirname "$0")" && pwd)"

[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ "$(cd "$HERE/../.." && pwd)" == "$APP_DIR" ]] || { echo "expected repo at $APP_DIR" >&2; exit 1; }

apt-get update -qq
apt-get install -y -qq ca-certificates curl fonts-dejavu-core

if ! command -v uv >/dev/null; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

id dashboard >/dev/null 2>&1 || useradd --system --home-dir "$STATE_DIR" --shell /usr/sbin/nologin dashboard

# Keep the uv-managed Python inside /opt so the dashboard user can read it.
cd "$APP_DIR"
UV_PYTHON_INSTALL_DIR="$APP_DIR/.python" uv sync --frozen --no-dev

# --- config ---------------------------------------------------------------
install -d -m 750 -o root -g dashboard "$CONF_DIR"
first_run=0
if [[ ! -f "$CONF_DIR/dashboard.env" ]]; then
    install -m 640 -o root -g dashboard "$HERE/dashboard.env.example" "$CONF_DIR/dashboard.env"
    first_run=1
fi
if grep -q '^DJANGO_SECRET_KEY=change-me$' "$CONF_DIR/dashboard.env"; then
    key="$("$APP_DIR/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(50))')"
    sed -i "s|^DJANGO_SECRET_KEY=change-me$|DJANGO_SECRET_KEY=$key|" "$CONF_DIR/dashboard.env"
fi
if [[ ! -f "$CONF_DIR/keys.env" ]]; then
    install -m 640 -o root -g dashboard "$HERE/keys.env.example" "$CONF_DIR/keys.env"
fi
install -d -m 755 -o dashboard -g dashboard "$STATE_DIR" "$STATE_DIR/out" "$STATE_DIR/static"

# `dashboard-manage <command>`: Django management as the dashboard user, with
# the same env as the services (createsuperuser, shell, fetch, render, ...).
install -m 755 "$HERE/dashboard-manage" /usr/local/bin/dashboard-manage

if (( first_run )); then
    echo ">>> Created $CONF_DIR/dashboard.env. Set the hostnames/URLs in it, then re-run this script."
    exit 0
fi

dashboard-manage migrate --noinput
dashboard-manage collectstatic --noinput -v0

# --- services ---------------------------------------------------------------
# Replaced by dashboard-web.service in the Django version.
if systemctl list-unit-files dashboard-http.service >/dev/null 2>&1; then
    systemctl disable --now dashboard-http.service 2>/dev/null || true
    rm -f /etc/systemd/system/dashboard-http.service
fi
install -m 644 "$HERE"/systemd/*.service "$HERE"/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable dashboard-web.service
systemctl restart dashboard-web.service
for t in weather sports calendar wotd render; do
    systemctl enable --now "dashboard-$t.timer"
done
systemctl list-timers 'dashboard-*' --no-pager

if ! dashboard-manage shell -c "from django.contrib.auth.models import User; raise SystemExit(0 if User.objects.filter(is_superuser=True).exists() else 1)" 2>/dev/null; then
    echo ">>> No admin account yet: run  dashboard-manage createsuperuser"
fi
