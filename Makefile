.PHONY: install run fetch render test lint help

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

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-13s %s\n", $$1, $$2}'
