"""Django app configuration for the weather app."""

from django.apps import AppConfig


class WeatherConfig(AppConfig):
    """Registers the weather app with Django and sets its default primary-key type."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "weather"
