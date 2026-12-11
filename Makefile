.PHONY: install fetch render preview lint help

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

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'
