from django.apps import AppConfig


class Config(AppConfig):
    verbose_name = "Biblioteca"
    name = "apps.library"
    label = "library"
    default_auto_field = "django.db.models.BigAutoField"
