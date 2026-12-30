from django.apps import AppConfig


class Config(AppConfig):
    verbose_name = "Redazione"
    name = "apps.newsroom"
    label = "newsroom"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from .questions import connect

        connect()
