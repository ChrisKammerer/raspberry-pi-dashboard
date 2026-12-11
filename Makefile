.PHONY: install fetch render preview lint push-secrets help

install:  ## Create .venv and install dependencies
	uv sync

fetch:  ## Run all fetchers once (uses .env.dev)
	uv run weather-fetch
	uv run sports-fetch
	uv run calendar-fetch
	uv run wotd-fetch

render:  ## Render out/dashboard.png from the local database
	uv run render-dashboard --force

preview: render  ## Render and serve on http://localhost:8080/dashboard.png
	uv run python -m http.server 8080 --directory out

lint:
	uv run ruff check dashboard deploy

SECRET_KEYS := WEATHER_API_KEY|WOTD_API_KEY|CALENDAR_ID
push-secrets:  ## Copy keys from .env.dev + Google creds to the LXC: make push-secrets LXC=root@host
	@test -n "$(LXC)" || { echo "usage: make push-secrets LXC=root@<host>"; exit 1; }
	@test "$$(grep -cE '^($(SECRET_KEYS))=.+' .env.dev)" -eq 3 || { echo ".env.dev is missing one of: $(SECRET_KEYS)"; exit 1; }
	grep -E '^($(SECRET_KEYS))=' .env.dev | ssh $(LXC) 'umask 027 && cat > /etc/dashboard/keys.env && chgrp dashboard /etc/dashboard/keys.env'
	cat google_calendar_secrets.json | ssh $(LXC) 'umask 027 && cat > /etc/dashboard/google_calendar_secrets.json && chgrp dashboard /etc/dashboard/google_calendar_secrets.json'
	cat token.pickle | ssh $(LXC) 'umask 077 && cat > /var/lib/dashboard/token.pickle && chown dashboard: /var/lib/dashboard/token.pickle'
	ssh $(LXC) 'systemctl start dashboard-fetch@weather dashboard-fetch@sports dashboard-fetch@calendar dashboard-fetch@wotd'

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-13s %s\n", $$1, $$2}'
