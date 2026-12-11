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

Configuration on the LXC is split in two, both read by systemd:

| File | Holds |
| --- | --- |
| `/etc/dashboard/dashboard.env` | Non-secret settings: paths, timezone, coordinates, panel size |
| `/etc/dashboard/keys.env` | API keys and calendar ID only (mode 640, `root:dashboard`) |

Your keys live in one place, `.env.dev` on your dev machine; `make push-secrets`
copies them, plus the Google credentials and token, to the LXC over SSH.

```sh
# on the LXC
git clone <this repo> /opt/dashboard
/opt/dashboard/deploy/lxc/install.sh        # first run creates both env files
vim /etc/dashboard/dashboard.env            # set coordinates/timezone

# on your dev machine
make push-secrets LXC=root@<lxc-host>       # writes keys.env, Google creds, token; runs fetchers
```

Update later with `cd /opt/dashboard && git pull && deploy/lxc/install.sh`
(it never overwrites existing env files). Rotate a key by editing `.env.dev` and
re-running `make push-secrets`.

The Google token has to be created on a machine with a browser: run
`make fetch` locally once to produce `token.pickle`. After that the LXC
refreshes it itself.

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
