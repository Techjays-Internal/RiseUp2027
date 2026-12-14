"""Django admin pages for browsing actuals, forecasts and agent runs."""

from django.contrib import admin

from weather.models import AgentRun, DailyActual, FeatureScale, ForecastSnapshot, Location


@admin.register(DailyActual)
class DailyActualAdmin(admin.ModelAdmin):
    """Admin list of observed weather, with a drill-down by date."""

    list_display = ("date", "tmax", "tmin", "precip", "wind", "rh")
    date_hierarchy = "date"


@admin.register(ForecastSnapshot)
class ForecastSnapshotAdmin(admin.ModelAdmin):
    """Admin list of stored forecasts, filterable by lead time."""

    list_display = ("target_date", "lead_days", "issued_on", "tmax", "tmin", "precip")
    list_filter = ("lead_days",)
    date_hierarchy = "target_date"


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    """Admin list of agent runs; every field is read-only, so runs stay as recorded."""

    list_display = ("created_at", "question", "as_of", "engine", "model", "error")
    readonly_fields = [f.name for f in AgentRun._meta.fields]


admin.site.register(Location)
admin.site.register(FeatureScale)
