from django.apps import AppConfig


class ProgramsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "programs"
    verbose_name = "Програми"

    def ready(self):
        from config import checks  # noqa: F401 - registers deployment checks
