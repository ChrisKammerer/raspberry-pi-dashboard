#!/usr/bin/env bash
# Install or update the dashboard backend inside a Debian/Ubuntu LXC.
# Run as root from a checkout at /opt/dashboard:
#   git clone <repo> /opt/dashboard && /opt/dashboard/deploy/lxc/install.sh
# Re-run after `git pull` to update.
set -euo pipefail

APP_DIR=/opt/dashboard
CONF_DIR=/etc/dashboard
HERE="$(cd "$(dirname "$0")" && pwd)"

[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ "$(cd "$HERE/../.." && pwd)" == "$APP_DIR" ]] || { echo "expected repo at $APP_DIR" >&2; exit 1; }

apt-get update -qq
apt-get install -y -qq ca-certificates curl fonts-dejavu-core

if ! command -v uv >/dev/null; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

id dashboard >/dev/null 2>&1 || useradd --system --home-dir /var/lib/dashboard --shell /usr/sbin/nologin dashboard

# Keep the uv-managed Python inside /opt so the dashboard user can read it.
cd "$APP_DIR"
UV_PYTHON_INSTALL_DIR="$APP_DIR/.python" uv sync --frozen --no-dev

install -d -m 750 -o root -g dashboard "$CONF_DIR"
if [[ ! -f "$CONF_DIR/dashboard.env" ]]; then
    install -m 640 -o root -g dashboard "$HERE/dashboard.env.example" "$CONF_DIR/dashboard.env"
    echo ">>> Edit $CONF_DIR/dashboard.env, then re-run this script."
fi
if [[ ! -f "$CONF_DIR/keys.env" ]]; then
    install -m 640 -o root -g dashboard "$HERE/keys.env.example" "$CONF_DIR/keys.env"
    echo ">>> Fill in $CONF_DIR/keys.env (or run 'make push-secrets' from your dev machine)."
fi
install -d -m 755 -o dashboard -g dashboard /var/lib/dashboard /var/lib/dashboard/out

install -m 644 "$HERE"/systemd/*.service "$HERE"/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now dashboard-http.service
for t in weather sports calendar wotd render; do
    systemctl enable --now "dashboard-$t.timer"
done
systemctl list-timers 'dashboard-*' --no-pager
