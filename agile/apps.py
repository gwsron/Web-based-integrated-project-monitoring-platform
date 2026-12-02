from django.apps import AppConfig


class AgileConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'agile'
    verbose_name = 'Agile Planning'

    def ready(self):
        import agile.signals  # noqa