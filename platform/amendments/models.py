from core.immutable import ImmutableModel
from declaration.models import ArticleVersion
from django.conf import settings
from django.db import models


class Amendment(models.Model):
    """A proposed change to the declaration. Only `state` and `target_version` evolve;
    the proposed content lives in immutable revisions."""

    FOUNDING = "founding"
    MODIFY = "modify"
    CREATE = "create"
    DELETE = "delete"
    MOVE = "move"
    KINDS = [FOUNDING, MODIFY, CREATE, DELETE, MOVE]

    OPEN = "open"
    UNDER_REVIEW = "under_review"
    ADOPTED = "adopted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    NEEDS_UPDATE = "needs_update"
    STATES = [OPEN, UNDER_REVIEW, ADOPTED, REJECTED, WITHDRAWN, NEEDS_UPDATE]

    kind = models.CharField(max_length=10, choices=[(k, k) for k in KINDS])
    target_version = models.ForeignKey(
        ArticleVersion, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="amendments"
    )
    state = models.CharField(max_length=13, choices=[(s, s) for s in STATES], default=OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"amendment {self.pk} ({self.kind}, {self.state})"

    @property
    def latest_revision(self):
        return self.revisions.order_by("-number").first()


class AmendmentRevision(ImmutableModel):
    """One immutable version of an amendment's proposed content."""

    amendment = models.ForeignKey(Amendment, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    proposed_title = models.CharField(max_length=200, blank=True)
    proposed_body = models.TextField(blank=True)
    proposed_position = models.PositiveIntegerField(null=True, blank=True)
    rationale = models.TextField()
    # Required when the amendment's author is an AI account, otherwise empty.
    transcript = models.ForeignKey(
        "accounts.Transcript", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(ImmutableModel.Meta):
        ordering = ["amendment", "number"]
        constraints = [
            models.UniqueConstraint(fields=["amendment", "number"], name="unique_revision_number"),
        ]


class FoundingItem(ImmutableModel):
    """One article created by a founding amendment."""

    amendment = models.ForeignKey(
        Amendment, on_delete=models.PROTECT, related_name="founding_items"
    )
    key = models.SlugField()
    position = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    body = models.TextField()

    class Meta(ImmutableModel.Meta):
        ordering = ["amendment", "position"]
        constraints = [
            models.UniqueConstraint(fields=["amendment", "key"], name="unique_founding_key"),
        ]


class Support(ImmutableModel):
    """A member's support for an amendment, at most one per member."""

    amendment = models.ForeignKey(Amendment, on_delete=models.PROTECT, related_name="supports")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supports"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(ImmutableModel.Meta):
        constraints = [
            models.UniqueConstraint(fields=["amendment", "user"], name="unique_support"),
        ]
