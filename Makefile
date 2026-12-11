.PHONY: install run fetch render test lint push-secrets help

DJ := uv run dashboard

install:  ## Create .venv, install dependencies, migrate the local database
	uv sync
	$(DJ) migrate

run:  ## Dev server: admin at http://localhost:8000/admin/
	$(DJ) runserver

fetch:  ## Fetch all data sources once (uses .env.dev)
	$(DJ) fetch all

render:  ## Re-render every dashboard into out/<id>.png
	$(DJ) render --force

test:
	$(DJ) test dashboard

lint:
	uv run ruff check dashboard config deploy

push-secrets:  ## Copy API keys from .env.dev (+ Google creds if present) to the LXC: make push-secrets LXC=root@host
	@test -n "$(LXC)" || { echo "usage: make push-secrets LXC=root@<host>"; exit 1; }
	@for k in WEATHER_API_KEY WOTD_API_KEY; do grep -qE "^$$k=.+" .env.dev || { echo ".env.dev is missing $$k"; exit 1; }; done
	grep -E '^(WEATHER_API_KEY|WOTD_API_KEY|CALENDAR_ID)=' .env.dev | ssh $(LXC) 'umask 027 && cat > /etc/dashboard/keys.env && chgrp dashboard /etc/dashboard/keys.env'
	@if [ -f google_calendar_secrets.json ]; then \
		ssh $(LXC) 'umask 027 && cat > /etc/dashboard/google_calendar_secrets.json && chgrp dashboard /etc/dashboard/google_calendar_secrets.json' < google_calendar_secrets.json; fi
	@if [ -f token.pickle ]; then \
		ssh $(LXC) 'umask 077 && cat > /var/lib/dashboard/token.pickle && chown dashboard: /var/lib/dashboard/token.pickle' < token.pickle; fi
	ssh $(LXC) 'systemctl restart dashboard-web && systemctl start dashboard-fetch@weather dashboard-fetch@sports dashboard-fetch@wotd'

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-13s %s\n", $$1, $$2}'
