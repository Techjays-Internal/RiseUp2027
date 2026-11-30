"""URL routes: the Django admin and the two JSON API endpoints."""

from django.contrib import admin
from django.urls import path

from weather import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/ask", views.ask, name="ask"),
    path("api/runs/<int:run_id>", views.run_detail, name="run-detail"),
]
