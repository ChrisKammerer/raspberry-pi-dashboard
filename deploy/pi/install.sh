#!/usr/bin/env bash
# Set up the Pi Zero 2 client. Run as root on the Pi (Raspberry Pi OS Lite):
#   sudo ./install.sh http://<lxc-host>:8080/dashboard.png
# Enable SPI first: sudo raspi-config nonint do_spi 0  (then reboot)
set -euo pipefail
URL="${1:?usage: install.sh <dashboard url>}"
HERE="$(cd "$(dirname "$0")" && pwd)"

apt-get update -qq
apt-get install -y -qq python3-pil python3-spidev python3-gpiozero python3-lgpio git

# Waveshare's driver library (provides waveshare_epd.epd4in26)
if [[ ! -d /opt/waveshare-epaper ]]; then
    git clone --depth 1 https://github.com/waveshareteam/e-Paper.git /opt/waveshare-epaper
fi

install -d /opt/dashboard-client
install -m 755 "$HERE/dashboard_client.py" /opt/dashboard-client/
if [[ ! -f /etc/default/dashboard-client ]]; then
    cat > /etc/default/dashboard-client <<CONF
DASHBOARD_URL=$URL
CLIENT_ARGS=--driver epd4in26
PYTHONPATH=/opt/waveshare-epaper/RaspberryPi_JetsonNano/python/lib
CONF
fi

install -m 644 "$HERE"/dashboard-client.service "$HERE"/dashboard-client.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now dashboard-client.timer
