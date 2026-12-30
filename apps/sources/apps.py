from django.apps import AppConfig


class Config(AppConfig):
    verbose_name = "Fonti e raccolta"
    name = "apps.sources"
    label = "sources"
    default_auto_field = "django.db.models.BigAutoField"
