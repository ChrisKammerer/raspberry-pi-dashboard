import tempfile
import time
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils.http import http_date
from PIL import Image, ImageDraw

from dashboard.cache import upsert_cache
from dashboard.fetchers.weather import WeatherFetcher
from dashboard.forms import DashboardSettingsForm
from dashboard.locations import LocationNotFound, ResolvedLocation
from dashboard.models import Dashboard, Message, weather_cache_key
from dashboard.render.dashboard import _wrap, render_image
from dashboard.render.fonts import font
from dashboard.services import render_dashboard, send_message

AUBURN = ResolvedLocation("Auburn, Alabama, USA", 32.61, -85.48, "America/Chicago")


class TempOutputMixin:
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        override = override_settings(DASHBOARD_OUTPUT_DIR=Path(tmp.name))
        override.enable()
        self.addCleanup(override.disable)

    def make_user(self, username, **location):
        user = User.objects.create_user(username, password="pw", first_name=username.title())
        if location:
            Dashboard.objects.filter(owner=user).update(**location)
            user.dashboard.refresh_from_db()
        return user


class DashboardModelTests(TempOutputMixin, TestCase):
    def test_new_user_gets_a_dashboard_with_unique_token(self):
        a, b = self.make_user("alice"), self.make_user("bob")
        self.assertTrue(a.dashboard.image_token)
        self.assertNotEqual(a.dashboard.image_token, b.dashboard.image_token)

    def test_rotate_token_changes_url(self):
        dashboard = self.make_user("alice").dashboard
        old = dashboard.get_image_url()
        dashboard.rotate_image_token()
        self.assertNotEqual(old, dashboard.get_image_url())

    def test_weather_key_shared_by_nearby_locations(self):
        self.assertEqual(weather_cache_key(32.6096, -85.4831), weather_cache_key(32.6104, -85.4799))


class SettingsFormTests(TempOutputMixin, TestCase):
    def test_location_resolves_coordinates_and_timezone(self):
        dashboard = self.make_user("alice").dashboard
        with mock.patch("dashboard.forms.resolve_location", return_value=AUBURN):
            form = DashboardSettingsForm(
                {"location_query": "Auburn, AL", "width": 800, "height": 480}, instance=dashboard
            )
            self.assertTrue(form.is_valid(), form.errors)
            form.save()
        dashboard.refresh_from_db()
        self.assertEqual(dashboard.location_name, AUBURN.name)
        self.assertEqual(dashboard.timezone, "America/Chicago")
        self.assertEqual(dashboard.weather_cache_key, "weather:32.61,-85.48")

    def test_unknown_location_is_a_form_error(self):
        dashboard = self.make_user("alice").dashboard
        with mock.patch("dashboard.forms.resolve_location", side_effect=LocationNotFound("zzz")):
            form = DashboardSettingsForm(
                {"location_query": "zzz", "width": 800, "height": 480}, instance=dashboard
            )
            self.assertFalse(form.is_valid())
        self.assertIn("location_query", form.errors)


class MessageTests(TempOutputMixin, TestCase):
    def test_message_rerenders_recipient_dashboard(self):
        alice, bob = self.make_user("alice"), self.make_user("bob")
        render_dashboard(bob.dashboard)
        before = Dashboard.objects.get(owner=bob).image_hash

        with self.captureOnCommitCallbacks(execute=True):
            send_message(alice, bob, "Dinner at 6!")

        after = Dashboard.objects.get(owner=bob)
        self.assertNotEqual(before, after.image_hash)
        self.assertEqual(after.latest_message().body, "Dinner at 6!")

    def test_newest_message_wins(self):
        alice, bob, carol = self.make_user("alice"), self.make_user("bob"), self.make_user("carol")
        send_message(alice, carol, "first")
        send_message(bob, carol, "second")
        self.assertEqual(carol.dashboard.latest_message().body, "second")

    def test_cannot_message_self_or_send_overlong(self):
        alice, bob = self.make_user("alice"), self.make_user("bob")
        with self.assertRaises(ValidationError):
            send_message(alice, alice, "hi me")
        with self.assertRaises(ValidationError):
            send_message(alice, bob, "x" * 141)


class RenderTests(TempOutputMixin, TestCase):
    def test_image_matches_panel_size_and_is_one_bit(self):
        dashboard = self.make_user("alice").dashboard
        img = render_image(dashboard)
        self.assertEqual(img.size, (800, 480))
        self.assertEqual(img.mode, "1")

    def test_unchanged_render_is_skipped(self):
        dashboard = self.make_user("alice").dashboard
        self.assertTrue(render_dashboard(dashboard))
        self.assertFalse(render_dashboard(dashboard))
        self.assertTrue(dashboard.image_path.exists())

    def test_renders_with_weather_and_long_message(self):
        alice = self.make_user("alice")
        bob = self.make_user("bob", latitude=32.61, longitude=-85.48, location_name="Auburn, AL")
        upsert_cache(bob.dashboard.weather_cache_key, {
            "current": {"temp": 71.6, "condition": "Partly cloudy", "wind_speed": 4.0, "humidity": 50},
            "hourly": [{"time": "2026-12-11 14:00", "condition": "Sunny", "temp": 73.0}],
        }, updated_at=alice.date_joined)
        send_message(alice, bob, "https://example.com/" + "a" * 100)
        render_image(bob.dashboard)  # must not raise

    def test_wrap_breaks_words_wider_than_line(self):
        draw = ImageDraw.Draw(Image.new("1", (10, 10)))
        lines = _wrap(draw, "x" * 200, font(20), 100, 50)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(draw.textlength(line, font=font(20)) <= 100 for line in lines))


class ImageViewTests(TempOutputMixin, TestCase):
    def test_unknown_token_404(self):
        self.assertEqual(self.client.get("/d/nope.png").status_code, 404)

    def test_serves_png_then_304_until_changed(self):
        alice, bob = self.make_user("alice"), self.make_user("bob")
        url = bob.dashboard.get_image_url()

        first = self.client.get(url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first["Content-Type"], "image/png")
        last_modified = first["Last-Modified"]

        self.assertEqual(self.client.get(url, HTTP_IF_MODIFIED_SINCE=last_modified).status_code, 304)

        time.sleep(1.1)  # Last-Modified has 1-second resolution
        with self.captureOnCommitCallbacks(execute=True):
            send_message(alice, bob, "new!")
        self.assertEqual(self.client.get(url, HTTP_IF_MODIFIED_SINCE=last_modified).status_code, 200)

    def test_image_view_needs_no_login(self):
        dashboard = self.make_user("alice").dashboard
        response = self.client.get(dashboard.get_image_url(), HTTP_IF_MODIFIED_SINCE=http_date(0))
        self.assertEqual(response.status_code, 200)


class FetchCommandTests(TempOutputMixin, TestCase):
    def test_weather_fetched_once_per_distinct_location(self):
        self.make_user("alice", latitude=32.6096, longitude=-85.4831)
        self.make_user("bob", latitude=32.6101, longitude=-85.4829)  # same ~1 km cell
        self.make_user("carol", latitude=41.88, longitude=-87.63)
        self.make_user("dave")  # no location

        with mock.patch.dict("os.environ", {"WEATHER_API_KEY": "k"}), \
                mock.patch.object(WeatherFetcher, "update_location") as update:
            call_command("fetch", "weather")
        self.assertEqual(sorted(c.args for c in update.call_args_list), [(32.61, -85.48), (41.88, -87.63)])

    def test_calendar_skipped_when_no_dashboard_uses_it(self):
        self.make_user("alice")
        with mock.patch("dashboard.fetchers.calendar.CalendarFetcher") as fetcher:
            call_command("fetch", "calendar")
        fetcher.assert_not_called()

    def test_next_hours_span_midnight(self):
        now = time.time()
        forecast = {"forecast": {"forecastday": [
            {"hour": [{"time_epoch": now + 1800, "time": "2026-12-11 23:00",
                       "condition": {"text": "Clear", "icon": "", "code": 1}, "temp_f": 40, "precip_in": 0}]},
            {"hour": [{"time_epoch": now + 1800 + 3600 * i, "time": f"2026-12-12 0{i}:00",
                       "condition": {"text": "Clear", "icon": "", "code": 1}, "temp_f": 39, "precip_in": 0}
                      for i in range(1, 4)]},
        ]}}
        self.assertEqual(len(WeatherFetcher.parse_next_hours(forecast, 3)), 3)


class WebMessagesTests(TempOutputMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.alice, self.bob, self.carol = (self.make_user(n) for n in ("alice", "bob", "carol"))

    def test_login_required(self):
        response = self.client.get("/messages/")
        self.assertRedirects(response, "/login/?next=/messages/")

    def test_login_page_logs_in(self):
        response = self.client.post("/login/", {"username": "alice", "password": "pw"})
        self.assertRedirects(response, "/messages/")

    def test_send_message_rerenders_recipient(self):
        self.client.force_login(self.alice)
        before = Dashboard.objects.get(owner=self.bob).image_hash
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post("/messages/", {"recipient": self.bob.pk, "body": "  Hi Bob!  "})
        self.assertRedirects(response, "/messages/")
        message = self.bob.received_messages.get()
        self.assertEqual((message.sender, message.body), (self.alice, "Hi Bob!"))
        self.assertNotEqual(before, Dashboard.objects.get(owner=self.bob).image_hash)

    def test_cannot_send_to_self_or_too_long(self):
        self.client.force_login(self.alice)
        self.client.post("/messages/", {"recipient": self.alice.pk, "body": "me"})
        self.client.post("/messages/", {"recipient": self.bob.pk, "body": "x" * 141})
        self.client.post("/messages/", {"recipient": self.bob.pk, "body": "   "})
        self.assertFalse(Message.objects.exists())

    def test_page_shows_only_own_messages(self):
        send_message(self.bob, self.alice, "for alice")
        send_message(self.bob, self.carol, "for carol")
        self.client.force_login(self.alice)
        page = self.client.get("/messages/").content.decode()
        self.assertIn("for alice", page)
        self.assertNotIn("for carol", page)
        self.assertNotIn(f'value="{self.alice.pk}"', page)  # can't pick yourself

    def test_admin_cannot_add_messages(self):
        admin_user = User.objects.create_superuser("root", password="pw")
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get("/admin/dashboard/message/add/").status_code, 403)


class GlyphTests(TestCase):
    def test_emoji_dropped_but_accents_and_punctuation_kept(self):
        from dashboard.render.fonts import drawable

        f = font(18)
        self.assertEqual(drawable("Party tonight 🎉 bring snacks", f), "Party tonight bring snacks")
        self.assertEqual(drawable("Café — “ok” …", f), "Café — “ok” …")
        self.assertEqual(drawable("🎉🎉", f), "")
