from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import RedirectView

from dashboard import views

urlpatterns = [
    # Family web app
    path("", RedirectView.as_view(pattern_name="messages"), name="home"),
    path("messages/", views.messages_page, name="messages"),
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # Admin (you), image endpoint (the Pis)
    path("admin/", admin.site.urls),
    path("d/<str:token>.png", views.dashboard_image, name="dashboard-image"),
    path("healthz", views.healthz),
]
