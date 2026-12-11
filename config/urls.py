from django.contrib import admin
from django.urls import path

from dashboard import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("d/<str:token>.png", views.dashboard_image, name="dashboard-image"),
    path("healthz", views.healthz),
]
