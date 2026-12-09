from contextlib import contextmanager
from contextvars import ContextVar

from amendments.models import Amendment
from core.immutable import ImmutableError, ImmutableModel
from debate.models import Reformulation
from declaration.models import ArticleVersion
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.signals import m2m_changed
from django.dispatch import receiver
from django.utils import timezone


class Review(models.Model):
    """A committee review of an amendment. Only `closed_at` evolves."""

    amendment = models.ForeignKey(Amendment, on_delete=models.PROTECT, related_name="reviews")
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    opened_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["opened_at", "id"]
        constraints = [
            # At most one open review per amendment, enforced by the database.
            models.UniqueConstraint(
                fields=["amendment"],
                condition=Q(closed_at__isnull=True),
                name="one_open_review_per_amendment",
            ),
        ]

    def __str__(self):
        return f"review {self.pk} of amendment {self.amendment_id}"

    @property
    def is_open(self) -> bool:
        return self.closed_at is None


class CommitteeVote(ImmutableModel):
    review = models.ForeignKey(Review, on_delete=models.PROTECT, related_name="votes")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approve = models.BooleanField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["review", "member"], name="unique_committee_vote"),
        ]


class MotivatedResponse(ImmutableModel):
    """The committee's public, signed decision on an amendment."""

    ADOPTED = "adopted"
    REJECTED = "rejected"

    review = models.OneToOneField(Review, on_delete=models.PROTECT, related_name="response")
    decision = models.CharField(max_length=8, choices=[(ADOPTED, ADOPTED), (REJECTED, REJECTED)])
    motivation = models.TextField()
    signatories = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]


class Adoption(ImmutableModel):
    """Links one created article version to its amendment and motivated response."""

    amendment = models.ForeignKey(Amendment, on_delete=models.PROTECT, related_name="adoptions")
    version = models.OneToOneField(
        ArticleVersion, on_delete=models.PROTECT, related_name="adoption"
    )
    response = models.ForeignKey(
        MotivatedResponse, on_delete=models.PROTECT, related_name="adoptions"
    )

    class Meta(ImmutableModel.Meta):
        ordering = ["id"]


class ArbitrationVote(ImmutableModel):
    reformulation = models.ForeignKey(
        Reformulation, on_delete=models.PROTECT, related_name="arbitration_votes"
    )
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    uphold = models.BooleanField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["reformulation", "member"], name="unique_arbitration_vote"
            ),
        ]


class Arbitration(ImmutableModel):
    """The committee's decision on an escalated reformulation."""

    UPHELD = "upheld"
    OVERRULED = "overruled"

    reformulation = models.OneToOneField(
        Reformulation, on_delete=models.PROTECT, related_name="arbitration"
    )
    decision = models.CharField(max_length=9, choices=[(UPHELD, UPHELD), (OVERRULED, OVERRULED)])
    motivation = models.TextField()
    signatories = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]


_signing = ContextVar("committee_signing", default=False)


@contextmanager
def allow_signatories():
    """Signatories are written once, by the service creating the decision."""
    token = _signing.set(True)
    try:
        yield
    finally:
        _signing.reset(token)


@receiver(m2m_changed, sender=MotivatedResponse.signatories.through)
@receiver(m2m_changed, sender=Arbitration.signatories.through)
def guard_signatories(sender, action, **kwargs):
    """Signatories of a published decision never change afterwards."""
    if action.startswith("pre_") and not (action == "pre_add" and _signing.get()):
        raise ImmutableError("Signatories of a decision cannot be changed.")
