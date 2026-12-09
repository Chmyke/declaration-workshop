from amendments.models import Amendment, AmendmentRevision
from core.immutable import ImmutableModel
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _


class Argument(ImmutableModel):
    """An argument for or against an amendment. Its text lives in immutable revisions.

    `contests` / `contests_rationale` (at most one) name the exact revision it contests;
    that requires an accepted reformulation by the same author (see services)."""

    PRO = "pro"
    CON = "con"
    SIDES = [PRO, CON]

    amendment = models.ForeignKey(Amendment, on_delete=models.PROTECT, related_name="arguments")
    side = models.CharField(max_length=3, choices=[(s, s) for s in SIDES])
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="arguments"
    )
    contests = models.ForeignKey(
        "ArgumentRevision",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="contested_by",
    )
    contests_rationale = models.ForeignKey(
        AmendmentRevision,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="contested_by",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(contests__isnull=True) | Q(contests_rationale__isnull=True),
                name="argument_contests_at_most_one",
            ),
        ]

    def clean(self):
        if self.contests_id and self.contests_rationale_id:
            raise ValidationError(_("An argument contests at most one target."))

    @property
    def latest_revision(self):
        return self.revisions.order_by("-number").first()


class ArgumentRevision(ImmutableModel):
    argument = models.ForeignKey(Argument, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    body = models.TextField()
    transcript = models.ForeignKey(
        "accounts.Transcript", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["argument", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["argument", "number"], name="unique_argument_revision_number"
            ),
        ]


class Reformulation(models.Model):
    """A contester's restatement of an argument (or rationale), to be accepted by its author
    before the contester may contest it. Only `state` and `decided_at` evolve."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REFUSED = "refused"
    ESCALATED = "escalated"
    UPHELD = "upheld"
    OVERRULED = "overruled"
    STATES = [PENDING, ACCEPTED, REFUSED, ESCALATED, UPHELD, OVERRULED]

    contester = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reformulations"
    )
    target_argument_revision = models.ForeignKey(
        ArgumentRevision,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reformulations",
    )
    target_rationale_revision = models.ForeignKey(
        AmendmentRevision,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reformulations",
    )
    body = models.TextField()
    transcript = models.ForeignKey(
        "accounts.Transcript", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    state = models.CharField(max_length=10, choices=[(s, s) for s in STATES], default=PENDING)
    created_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        target_argument_revision__isnull=False,
                        target_rationale_revision__isnull=True,
                    )
                    | Q(
                        target_argument_revision__isnull=True,
                        target_rationale_revision__isnull=False,
                    )
                ),
                name="reformulation_exactly_one_target",
            ),
        ]

    def __str__(self):
        return f"reformulation {self.pk} ({self.state})"

    def clean(self):
        if bool(self.target_argument_revision_id) == bool(self.target_rationale_revision_id):
            raise ValidationError(_("A reformulation has exactly one target."))

    @property
    def target(self):
        return self.target_argument_revision or self.target_rationale_revision
