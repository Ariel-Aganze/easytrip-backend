from django.apps import AppConfig


class TicketingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ticketing"
    verbose_name = "Ticketing"

    def ready(self):
        from . import signals  # noqa: F401  (connect receivers)
