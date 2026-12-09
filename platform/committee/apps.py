from django.apps import AppConfig


class CommitteeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "committee"

    def ready(self):
        from amendments.signals import amendment_withdrawn

        from .services import cancel_review_on_withdrawal

        amendment_withdrawn.connect(
            cancel_review_on_withdrawal, dispatch_uid="committee.cancel_review_on_withdrawal"
        )
