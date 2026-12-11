from django import forms
from django.conf import settings
from django.contrib.auth.models import User

from dashboard.locations import LocationNotFound, resolve_location
from dashboard.models import Dashboard, Message


class DashboardSettingsForm(forms.ModelForm):
    """User-editable dashboard settings. Used by the admin now, the web UI later.

    Changing the location looks it up and fills in coordinates and time zone.
    """

    class Meta:
        model = Dashboard
        fields = ["location_query", "show_calendar", "width", "height"]

    def clean_location_query(self):
        query = self.cleaned_data["location_query"].strip()
        if not query:
            self.instance.location_name = ""
            self.instance.latitude = self.instance.longitude = None
            return query
        if query == self.instance.location_query and self.instance.has_location:
            return query
        try:
            place = resolve_location(query)
        except LocationNotFound:
            raise forms.ValidationError(f'Couldn\'t find "{query}". Try a city and state, or a ZIP code.')
        except Exception:
            raise forms.ValidationError("Location lookup failed; try again in a minute.")
        self.instance.location_name = place.name
        self.instance.latitude, self.instance.longitude = place.latitude, place.longitude
        self.instance.timezone = place.timezone
        return query


class MessageForm(forms.ModelForm):
    """Send a message from the logged-in user to another family member."""

    class Meta:
        model = Message
        fields = ["recipient", "body"]
        labels = {"recipient": "To", "body": "Message"}
        help_texts = {"body": "Emoji won't show on the e-ink screen."}
        widgets = {
            "body": forms.Textarea(attrs={
                "rows": 3,
                "maxlength": settings.DASHBOARD_MESSAGE_MAX_LENGTH,
                "placeholder": "Shows on their dashboard until they get a newer one",
            }),
        }

    def __init__(self, *args, sender, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sender = sender
        recipients = (
            User.objects.filter(is_active=True, dashboard__isnull=False)
            .exclude(pk=sender.pk)
            .order_by("first_name", "username")
        )
        field = self.fields["recipient"]
        field.queryset = recipients
        field.empty_label = "Choose someone…"
        field.label_from_instance = lambda user: user.first_name or user.get_username()

    def clean_body(self):
        return self.cleaned_data["body"].strip()
