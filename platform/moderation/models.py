from committee.models import guard_signatories
from core.immutable import ImmutableModel
from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models.signals import m2m_changed
from django.utils import timezone


class Masking(ImmutableModel):
    """A contribution hidden by the committee, for a public reason. The content stays in the
    database; only its display is replaced. One masking per object, decided once."""

    content_type = models.ForeignKey(ContentType, on_delete=models.PROTECT, related_name="+")
    object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey("content_type", "object_id")
    reason = models.TextField()
    # The members who voted to mask; written once by `mask`.
    decided_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["content_type", "object_id"], name="one_masking"),
        ]

    def __str__(self):
        return f"masking of {self.content_type.model} {self.object_id}"


def is_masked(obj) -> bool:
    """True iff a masking exists for `obj` (a pure query, usable from any app)."""
    return Masking.objects.filter(
        content_type=ContentType.objects.get_for_model(type(obj)), object_id=obj.pk
    ).exists()


# Same guard as the committee signatories: writable only inside `allow_signatories()`.
m2m_changed.connect(
    guard_signatories,
    sender=Masking.decided_by.through,
    dispatch_uid="moderation.guard_decided_by",
)
