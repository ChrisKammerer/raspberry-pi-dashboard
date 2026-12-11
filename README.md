# E-ink dashboards

Each user has an account and their own e-ink dashboard: weather for
their location, the latest message someone sent them, the Cubs, and a word of
the day. A Django app in a homelab LXC fetches the data, renders an 800×480
1-bit PNG per dashboard, and serves it. Each Raspberry Pi Zero 2 (Waveshare
4.26" e-Paper HAT) polls its own image over Tailscale and redraws only when it
changes.

```
                 LXC (on the tailnet, behind the reverse proxy)
systemd timers ─▶ dashboard fetch <source> ─▶ cache ─▶ dashboard render ─▶ out/<id>.png
                                                            ▲
admin / future web UI ─▶ settings, messages ─(re-render)────┘
                                                            │
Pi Zero 2 (tailnet) ── every 2 min, If-Modified-Since ─▶ /d/<token>.png ─▶ e-ink (on change)
```

## Concepts

| | |
| --- | --- |
| **User** | A person with an account (Django user). Gets a dashboard automatically. |
| **Dashboard** | One per user: location (sets coordinates *and* time zone), optional calendar section, panel size, and a secret image token. |
| **Message** | Sent from one user to another in the web app (`/messages/`). A dashboard shows its newest message until a newer one arrives; sending one re-renders the recipient's image immediately. Emoji are dropped on the e-ink screen (the font has none). |
| **Image URL** | `/d/<token>.png`, needs no login, so the Pi can fetch it. The token is the credential; rotate it from the admin if a Pi goes missing. |
| **Cache** | Fetched API data, shared: weather is fetched once per distinct location (~1 km), not once per dashboard. |

**Web app** (users, phones first): log in at `/login/`, then `/messages/` to
send a message and see what's on your own dashboard.

**Admin** (`/admin/`, Unfold theme, you): create users, set locations, preview
each dashboard and copy its image URL. Messages are a read-only log there.

Both build on `dashboard/services.py` and `dashboard/forms.py`.

## Code layout

| Path | What |
| --- | --- |
| `config/` | Django project settings (all from env vars) |
| `dashboard/models.py` | Dashboard, Message, CacheEntry |
| `dashboard/services.py` | Render, re-render on change, send message |
| `dashboard/views.py`, `templates/`, `static/` | Web app pages and the Pi image endpoint |
| `dashboard/forms.py` | Dashboard settings form, incl. location lookup |
| `dashboard/fetchers/` | One fetcher per external API |
| `dashboard/render/` | Draws a dashboard into a 1-bit image (Pillow) |
| `dashboard/management/commands/` | `fetch`, `render` |
| `deploy/lxc/`, `deploy/pi/` | systemd units, env templates, installers |

## Local development

```sh
cp .env-template .env.dev     # fill in API keys
make install                  # uv sync + migrate
uv run dashboard createsuperuser
make run                      # http://localhost:8000/ (web app), /admin/
make fetch                    # after setting a location on a dashboard
make test
```

## Deploy: LXC

The LXC needs to be on your tailnet so the Pis can reach it. For an
unprivileged Proxmox LXC, pass `/dev/net/tun` through first, then
`curl -fsSL https://tailscale.com/install.sh | sh && tailscale up`.

Configuration is two files, both read by systemd:

| File | Holds |
| --- | --- |
| `/etc/dashboard/dashboard.env` | Hostnames/URLs, paths, defaults, Django secret key (generated) |
| `/etc/dashboard/keys.env` | API keys only: `WEATHER_API_KEY`, `WOTD_API_KEY`, optional `CALENDAR_ID` (640, `root:dashboard`) |

```sh
# on the LXC
git clone <this repo> /opt/dashboard
/opt/dashboard/deploy/lxc/install.sh     # 1st run: creates dashboard.env, then stops
vim /etc/dashboard/dashboard.env         # hostnames, DASHBOARD_PUBLIC_URL
/opt/dashboard/deploy/lxc/install.sh     # migrates, starts web app + timers
# put your API keys in /etc/dashboard/keys.env (install.sh created it, 640 root:dashboard)
systemctl restart dashboard-web
dashboard-manage fetch all
dashboard-manage createsuperuser
```

If you replace `keys.env` rather than edit it, keep it owned by `root:dashboard`
with mode 640 so the services can read it and other users can't.

Point the reverse proxy at `http://<lxc>:8000`. Logins require HTTPS (secure
cookies), so use the admin through the proxy, not the raw port.

Update: `cd /opt/dashboard && git pull && deploy/lxc/install.sh`.
Run any management command with `dashboard-manage`, e.g.
`dashboard-manage fetch all`, `dashboard-manage render --force`.
Check: `systemctl list-timers 'dashboard-*'`, `journalctl -u dashboard-web -u 'dashboard-fetch@*'`.

## Deploy: Pi Zero 2

On Raspberry Pi OS Lite, join the tailnet (`curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up`),
make sure your Tailscale ACLs let it reach the LXC, then:

```sh
sudo raspi-config nonint do_spi 0 && sudo reboot
# copy deploy/pi/ to the Pi; take the image URL from that user's dashboard in the admin
sudo ./install.sh https://<dashboard-host>/d/<token>.png
```

Test without touching the panel:
`python3 /opt/dashboard-client/dashboard_client.py <url> --dry-run --force`.
Options such as `--rotate 180` go in `CLIENT_ARGS` in `/etc/default/dashboard-client`.

## Calendar (optional)

Off by default per dashboard (`show_calendar`). Uses one shared Google
Calendar (`CALENDAR_ID`); create `token.pickle` by running
`uv run dashboard fetch calendar` locally with a dashboard that has it enabled.
On the LXC, put the Google client secrets at `GOOGLE_CREDENTIALS_PATH`
(`/etc/dashboard/`, 640 `root:dashboard`) and `token.pickle` at
`GOOGLE_TOKEN_PATH` (`/var/lib/dashboard/`, owned by `dashboard`, 600); the
service refreshes the token itself, so it must be writable by that user.
