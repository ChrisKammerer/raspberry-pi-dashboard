import secrets
from zoneinfo import ZoneInfo, available_timezones

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator, MinLengthValidator
from django.db import models
from django.urls import reverse


def new_image_token() -> str:
    return secrets.token_urlsafe(24)


def validate_timezone(value: str) -> None:
    if value not in available_timezones():
        raise ValidationError(f"Unknown time zone: {value}")


def default_width() -> int:
    return settings.DASHBOARD_DEFAULT_WIDTH


def default_height() -> int:
    return settings.DASHBOARD_DEFAULT_HEIGHT


def default_timezone() -> str:
    return settings.TIME_ZONE


class Dashboard(models.Model):
    """One e-ink dashboard per user, and the settings that user controls."""

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dashboard"
    )

    # Location: what the user typed, and what weatherapi resolved it to.
    location_query = models.CharField(
        "location", max_length=100, blank=True,
        help_text='City, ZIP or "lat,lon", e.g. "Auburn, AL" or "36830".',
    )
    location_name = models.CharField(max_length=150, blank=True, editable=False)
    latitude = models.FloatField(null=True, blank=True, editable=False)
    longitude = models.FloatField(null=True, blank=True, editable=False)
    timezone = models.CharField(
        max_length=64, default=default_timezone, validators=[validate_timezone],
        help_text="Set automatically from the location.",
    )

    # Optional sections
    show_calendar = models.BooleanField(
        default=False, help_text="Show the shared Google Calendar (CALENDAR_ID)."
    )

    # Panel
    width = models.PositiveIntegerField(default=default_width)
    height = models.PositiveIntegerField(default=default_height)

    # Image delivery: the Pi fetches /d/<image_token>.png without logging in,
    # so the token is the only thing protecting this dashboard's contents.
    image_token = models.CharField(
        max_length=64, unique=True, default=new_image_token, editable=False
    )
    image_hash = models.CharField(max_length=64, blank=True, editable=False)
    rendered_at = models.DateTimeField(null=True, blank=True, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["owner__username"]

    def __str__(self) -> str:
        return f"{self.owner_display_name}'s dashboard"

    @property
    def owner_display_name(self) -> str:
        return self.owner.first_name or self.owner.get_username()

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def has_location(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def weather_cache_key(self) -> str | None:
        if not self.has_location:
            return None
        return weather_cache_key(self.latitude, self.longitude)

    @property
    def image_path(self):
        return settings.DASHBOARD_OUTPUT_DIR / f"{self.pk}.png"

    def get_image_url(self) -> str:
        return reverse("dashboard-image", args=[self.image_token])

    def rotate_image_token(self) -> None:
        """Invalidate the current image URL (e.g. a Pi was lost)."""
        self.image_token = new_image_token()
        self.save(update_fields=["image_token", "updated_at"])

    def latest_message(self) -> "Message | None":
        return self.owner.received_messages.select_related("sender").first()


def weather_cache_key(lat: float, lon: float) -> str:
    # ~1 km precision: nearby dashboards share one fetch.
    return f"weather:{lat:.2f},{lon:.2f}"


class Message(models.Model):
    """A note one family member sends to another's dashboard.

    The recipient's dashboard shows their newest message until a newer one arrives.
    """

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_messages"
    )
    body = models.TextField(
        validators=[
            MinLengthValidator(1),
            MaxLengthValidator(settings.DASHBOARD_MESSAGE_MAX_LENGTH),
        ],
        help_text=f"Up to {settings.DASHBOARD_MESSAGE_MAX_LENGTH} characters, so it fits the screen.",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"{self.sender} → {self.recipient}: {self.body[:40]}"

    def clean(self) -> None:
        if self.sender_id and self.sender_id == self.recipient_id:
            raise ValidationError("You can't send a message to yourself.")


class CacheEntry(models.Model):
    """Latest data from an external API, shared by every dashboard that needs it."""

    key = models.CharField(max_length=100, primary_key=True)
    data = models.JSONField()
    updated_at = models.DateTimeField()
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "cache entries"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key
