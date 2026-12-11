from django.conf import settings
from django.contrib import messages as django_messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.cache import get_conditional_response
from django.utils.http import http_date
from django.views.decorators.http import require_safe

from dashboard.forms import MessageForm
from dashboard.models import Dashboard
from dashboard.services import render_dashboard


@require_safe
def dashboard_image(request, token):
    """The Pi's endpoint. No login: the unguessable token is the credential.

    Answers If-Modified-Since with 304 so the Pi only redraws on real changes.
    """
    dashboard = get_object_or_404(Dashboard.objects.select_related("owner"), image_token=token)
    path = dashboard.image_path
    if not path.exists() or dashboard.rendered_at is None:
        render_dashboard(dashboard, force=True)

    last_modified = int(dashboard.rendered_at.timestamp())
    not_modified = get_conditional_response(request, last_modified=last_modified)
    if not_modified is not None:
        return not_modified

    try:
        response = FileResponse(path.open("rb"), content_type="image/png")
    except FileNotFoundError:
        raise Http404
    response["Last-Modified"] = http_date(last_modified)
    response["Cache-Control"] = "no-cache"
    return response


def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


# --- Family web app ---------------------------------------------------------


@login_required
def messages_page(request):
    """Send a message, and see what's on your own dashboard."""
    if request.method == "POST":
        form = MessageForm(request.POST, sender=request.user)
        if form.is_valid():
            message = form.save()  # post_save re-renders the recipient's dashboard
            name = message.recipient.first_name or message.recipient.get_username()
            django_messages.success(request, f"Sent! It'll be on {name}'s dashboard within a couple of minutes.")
            return redirect("messages")
    else:
        form = MessageForm(sender=request.user)

    received = request.user.received_messages.select_related("sender")[:20]
    sent = request.user.sent_messages.select_related("recipient")[:20]
    return render(request, "dashboard/messages.html", {
        "form": form,
        "current": received[0] if received else None,
        "received": received[1:],
        "sent": sent,
        "max_length": settings.DASHBOARD_MESSAGE_MAX_LENGTH,
    })
