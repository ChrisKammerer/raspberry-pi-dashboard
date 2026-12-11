import logging

from django.core.management.base import BaseCommand, CommandError

from dashboard.models import Dashboard

log = logging.getLogger(__name__)
SOURCES = ["weather", "sports", "wotd", "calendar"]


def fetch_weather() -> None:
    from dashboard.fetchers.weather import WeatherFetcher

    locations = {
        (round(lat, 2), round(lon, 2))
        for lat, lon in Dashboard.objects.exclude(latitude=None).values_list("latitude", "longitude")
    }
    if not locations:
        log.info("weather: no dashboards have a location yet")
        return
    fetcher = WeatherFetcher()
    for lat, lon in sorted(locations):  # one call per distinct location, not per dashboard
        fetcher.update_location(lat, lon)
    log.info("weather: fetched %d location(s)", len(locations))


def fetch_sports() -> None:
    from dashboard.fetchers.sports import SportsFetcher

    SportsFetcher().get_events()


def fetch_wotd() -> None:
    from dashboard.fetchers.wotd import WOTDFetcher

    WOTDFetcher().update_wotd()


def fetch_calendar() -> None:
    if not Dashboard.objects.filter(show_calendar=True).exists():
        log.info("calendar: no dashboard shows the calendar; skipping")
        return
    from dashboard.fetchers.calendar import CalendarFetcher

    CalendarFetcher().update_calendar()


FETCHERS = {"weather": fetch_weather, "sports": fetch_sports, "wotd": fetch_wotd, "calendar": fetch_calendar}


class Command(BaseCommand):
    help = "Fetch data from external APIs into the cache."

    def add_arguments(self, parser):
        parser.add_argument("sources", nargs="+", choices=SOURCES + ["all"])

    def handle(self, *args, sources, **options):
        names = SOURCES if "all" in sources else sources
        failed = []
        for name in names:
            try:
                FETCHERS[name]()
            except Exception:
                # One broken API shouldn't stop the others; the cache keeps old data.
                log.exception("%s: fetch failed", name)
                failed.append(name)
        if failed:
            raise CommandError(f"failed: {', '.join(failed)}")
