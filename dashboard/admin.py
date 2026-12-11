from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.shortcuts import redirect
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import action, display
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from dashboard.forms import DashboardSettingsForm
from dashboard.models import CacheEntry, Dashboard, Message
from dashboard.services import render_dashboard

# --- Users: re-register with Unfold styling ------------------------------

admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    list_display = ["username", "first_name", "dashboard_location", "is_staff", "last_login"]

    @display(description="Dashboard location")
    def dashboard_location(self, obj):
        dashboard = getattr(obj, "dashboard", None)
        return dashboard.location_name if dashboard and dashboard.location_name else "—"


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass


# --- Dashboards -----------------------------------------------------------


@admin.register(Dashboard)
class DashboardAdmin(ModelAdmin):
    form = DashboardSettingsForm
    list_display = ["__str__", "location_name", "timezone", "show_calendar", "rendered_at"]
    list_select_related = ["owner"]
    search_fields = ["owner__username", "owner__first_name", "location_name"]
    readonly_fields = ["owner", "location_name", "timezone", "coordinates", "image_url", "preview"]
    fieldsets = [
        (None, {"fields": ["owner"]}),
        ("Location", {"fields": ["location_query", "location_name", "coordinates", "timezone"]}),
        ("Display", {"fields": ["show_calendar", "width", "height"]}),
        ("Image", {"fields": ["image_url", "preview"]}),
    ]
    actions = ["rerender", "rotate_token"]
    actions_detail = ["rerender_one"]

    def has_add_permission(self, request):
        return False  # created automatically with each user

    @display(description="Coordinates")
    def coordinates(self, obj):
        return f"{obj.latitude:.4f}, {obj.longitude:.4f}" if obj.has_location else "—"

    @display(description="Image URL for the Pi")
    def image_url(self, obj):
        if not obj.pk:
            return "—"
        url = settings.DASHBOARD_PUBLIC_URL.rstrip("/") + obj.get_image_url()
        return format_html("<code style='user-select:all'>{}</code>", url)

    @display(description="Preview")
    def preview(self, obj):
        if not obj.pk:
            return "—"
        stamp = obj.rendered_at.timestamp() if obj.rendered_at else 0
        return format_html(
            "<img src='{}?v={}' width='{}' style='border:1px solid #888;max-width:100%;image-rendering:pixelated'>",
            obj.get_image_url(), int(stamp), obj.width,
        )

    @action(description="Re-render selected dashboards")
    def rerender(self, request, queryset):
        changed = sum(render_dashboard(d, force=True) for d in queryset.select_related("owner"))
        self.message_user(request, f"Re-rendered {changed} dashboard(s).")

    @action(description="Rotate image URL (the Pi will need the new URL)")
    def rotate_token(self, request, queryset):
        for dashboard in queryset:
            dashboard.rotate_image_token()
        self.message_user(request, "New image URLs issued; update the affected Pis.", messages.WARNING)

    @action(description="Re-render now", url_path="rerender")
    def rerender_one(self, request, object_id):
        dashboard = Dashboard.objects.select_related("owner").get(pk=object_id)
        render_dashboard(dashboard, force=True)
        self.message_user(request, "Re-rendered.")
        return redirect("admin:dashboard_dashboard_change", object_id)


# --- Messages -------------------------------------------------------------


@admin.register(Message)
class MessageAdmin(ModelAdmin):
    list_display = ["created_at", "sender", "recipient", "body"]
    list_filter = ["recipient", "sender"]
    list_select_related = ["sender", "recipient"]
    search_fields = ["body"]
    date_hierarchy = "created_at"

    def get_fields(self, request, obj=None):
        # Sending as yourself: the sender is the logged-in user.
        return ["recipient", "body"] if obj is None else ["sender", "recipient", "body", "created_at"]

    def get_readonly_fields(self, request, obj=None):
        return [] if obj is None else ["sender", "recipient", "body", "created_at"]

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is None:
            form.base_fields["recipient"].queryset = User.objects.exclude(pk=request.user.pk)
        return form

    def save_model(self, request, obj, form, change):
        if not change:
            obj.sender = request.user
        super().save_model(request, obj, form, change)


# --- Cache (read-only, for debugging fetchers) -----------------------------


@admin.register(CacheEntry)
class CacheEntryAdmin(ModelAdmin):
    list_display = ["key", "updated_at", "expires_at"]
    readonly_fields = ["key", "data", "updated_at", "expires_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
