from django.core.management.base import BaseCommand
from django.utils import timezone

from debate.services import escalate_due


class Command(BaseCommand):
    help = "Escalate overdue or repeatedly refused reformulations to the committee."

    def handle(self, *args, **options):
        escalated = escalate_due(timezone.now())
        self.stdout.write(f"{len(escalated)} reformulation(s) escalated.")
