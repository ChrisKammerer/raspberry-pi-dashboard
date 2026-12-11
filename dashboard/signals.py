from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from dashboard.models import Dashboard, Message
from dashboard.services import render_soon


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_dashboard_for_new_user(sender, instance, created, **kwargs):
    if created and not kwargs.get("raw"):
        Dashboard.objects.get_or_create(owner=instance)


@receiver(post_save, sender=Dashboard)
def rerender_on_settings_change(sender, instance, **kwargs):
    if not kwargs.get("raw"):
        render_soon(instance.pk)


@receiver(post_save, sender=Message)
def rerender_recipient_on_new_message(sender, instance, created, **kwargs):
    if created and not kwargs.get("raw"):
        dashboard_id = Dashboard.objects.filter(owner_id=instance.recipient_id).values_list("pk", flat=True).first()
        if dashboard_id:
            render_soon(dashboard_id)
