from django import forms

from dashboard.locations import LocationNotFound, resolve_location
from dashboard.models import Dashboard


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
