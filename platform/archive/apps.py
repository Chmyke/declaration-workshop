from django.apps import AppConfig


class ArchiveConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "archive"

    def ready(self):
        from committee.signals import amendment_adopted

        from .services import export_after_adoption_receiver

        amendment_adopted.connect(
            export_after_adoption_receiver, dispatch_uid="archive.export_after_adoption"
        )
