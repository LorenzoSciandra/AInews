from django.apps import AppConfig


class Config(AppConfig):
    verbose_name = "Attività periodiche"
    name = "apps.jobs"
    label = "jobs"
    default_auto_field = "django.db.models.BigAutoField"
