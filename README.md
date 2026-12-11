# Raspberry Pi e-ink dashboard

A homelab LXC fetches weather, calendar, Cubs and word-of-the-day data, renders
an 800×480 1-bit PNG, and serves it over HTTP. A Raspberry Pi Zero 2 with a
Waveshare 4.26" e-Paper HAT polls that image and redraws the panel only when it
changes.

```
LXC                                                   Pi Zero 2
systemd timers → *-fetch → SQLite → render-dashboard  dashboard-client.timer (2 min)
                                     ↓                  ↓ If-Modified-Since
                          /var/lib/dashboard/out/dashboard.png ← HTTP :8080
                                                        ↓ on 200 only
                                                      e-ink panel
```

## Layout

| Path | What |
| --- | --- |
| `dashboard/fetchers/` | One fetcher per data source; each writes to the SQLite cache |
| `dashboard/render/` | Draws the cache into `dashboard.png` (Pillow, 1-bit) |
| `dashboard/settings.py` | All configuration, from env vars |
| `deploy/lxc/` | systemd units, env template and installer for the LXC |
| `deploy/pi/` | Client script, systemd units and installer for the Pi |

## Local development

```sh
cp .env-template .env.dev   # fill in keys
make install
make fetch                  # populate database.db
make preview                # http://localhost:8080/dashboard.png
```

## Deploy: LXC (Debian/Ubuntu)

```sh
git clone <this repo> /opt/dashboard
/opt/dashboard/deploy/lxc/install.sh        # first run creates /etc/dashboard/dashboard.env
vim /etc/dashboard/dashboard.env
cp google_calendar_secrets.json /etc/dashboard/
cp token.pickle /var/lib/dashboard/ && chown dashboard: /var/lib/dashboard/token.pickle
/opt/dashboard/deploy/lxc/install.sh        # installs and starts the timers
```

Update later with `cd /opt/dashboard && git pull && deploy/lxc/install.sh`.

The Google token has to be created on a machine with a browser: run
`calendar-fetch` locally once, then copy `token.pickle` over. After that it
refreshes itself.

Check it: `systemctl list-timers 'dashboard-*'`, `journalctl -u 'dashboard-*'`,
and `curl -I http://<lxc>:8080/dashboard.png`.

## Deploy: Pi Zero 2

On Raspberry Pi OS Lite:

```sh
sudo raspi-config nonint do_spi 0 && sudo reboot
# copy deploy/pi/ to the Pi, then:
sudo ./install.sh http://<lxc>:8080/dashboard.png
```

Test without touching the panel:
`python3 /opt/dashboard-client/dashboard_client.py <url> --dry-run --force`.
Options such as `--rotate 180` go in `CLIENT_ARGS` in `/etc/default/dashboard-client`.
