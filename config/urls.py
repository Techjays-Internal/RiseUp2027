"""URL routes: the React page, the Django admin and the JSON API."""

from django.contrib import admin
from django.urls import path

from weather import usage_views, views

urlpatterns = [
    path("", views.frontend, name="frontend"),
    path("admin/", admin.site.urls),
    path("api/ask", views.ask, name="ask"),
    path("api/runs", views.runs, name="runs"),
    path("api/legend", views.sky_legend, name="legend"),
    path("api/status", views.data_status, name="status"),
    path("api/runs/<int:run_id>", views.run_detail, name="run-detail"),
    path("api/usage/summary", usage_views.summary, name="usage-summary"),
    path("api/usage/calls", usage_views.calls, name="usage-calls"),
    path("api/usage/calls/<int:call_id>", usage_views.call_detail, name="usage-call"),
]
