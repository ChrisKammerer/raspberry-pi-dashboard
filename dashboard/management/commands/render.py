from django.core.management.base import BaseCommand

from dashboard.models import Dashboard
from dashboard.services import render_all, render_dashboard


class Command(BaseCommand):
    help = "Re-render dashboard images (only rewrites ones whose pixels changed)."

    def add_arguments(self, parser):
        parser.add_argument("--user", help="only this username's dashboard")
        parser.add_argument("--force", action="store_true", help="rewrite even if unchanged")

    def handle(self, *args, user=None, force=False, **options):
        if user:
            dashboard = Dashboard.objects.select_related("owner").get(owner__username=user)
            changed = int(render_dashboard(dashboard, force=force))
        else:
            changed = render_all(force=force)
        self.stdout.write(f"{changed} dashboard(s) changed")
