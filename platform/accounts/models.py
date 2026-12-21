import secrets

from core.immutable import ImmutableModel
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .rules import INVITATION_EXPIRY, KIND_AI, KIND_HUMAN, STANCES


class User(AbstractUser):
    """A workshop member. `public_handle` is the only public identifier."""

    KIND_CHOICES = [(KIND_HUMAN, _("Human")), (KIND_AI, _("AI"))]

    public_handle = models.SlugField(unique=True)
    display_name = models.CharField(max_length=150)
    kind = models.CharField(max_length=5, choices=KIND_CHOICES, default=KIND_HUMAN)
    is_committee = models.BooleanField(default=False)
    licence_accepted_at = models.DateTimeField(null=True, blank=True)
    # Private: when the member was last seen (see accounts.middleware), never published;
    # anonymization clears it.
    last_seen_at = models.DateTimeField(null=True, blank=True)
    # Public but optional; None means "not declared". Anonymization clears it.
    stance = models.SmallIntegerField(null=True, blank=True, choices=STANCES)
    ai_system = models.CharField(max_length=100, blank=True)
    ai_version = models.CharField(max_length=100, blank=True)
    responsible = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ai_accounts",
        limit_choices_to={"kind": KIND_HUMAN},
    )

    def __str__(self):
        return self.public_handle

    def clean(self):
        super().clean()
        if self.kind == KIND_AI:
            if self.responsible_id is None:
                raise ValidationError(
                    {"responsible": _("An AI account needs a responsible human.")}
                )
            if self.responsible.kind != KIND_HUMAN:
                raise ValidationError({"responsible": _("The responsible account must be human.")})
        elif self.responsible_id is not None:
            raise ValidationError({"responsible": _("Only AI accounts have a responsible human.")})

    def save(self, *args, **kwargs):
        if not self.username:
            self.username = self.public_handle
        super().save(*args, **kwargs)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def default_expiry():
    return timezone.now() + INVITATION_EXPIRY


class Invitation(models.Model):
    """A single-use invitation; the email is private and never published."""

    email = models.EmailField()
    token = models.CharField(max_length=64, unique=True, default=new_token, editable=False)
    invited_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="invitations")
    expires_at = models.DateTimeField(default=default_expiry)
    accepted_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Invitation({self.pk})"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()


class Transcript(ImmutableModel):
    """The conversation behind an AI account's contribution, uploaded by its responsible
    human and published so anyone can check how the contribution came about."""

    ai_account = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="transcripts",
        limit_choices_to={"kind": KIND_AI},
    )
    uploaded_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name="uploaded_transcripts"
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Transcript({self.pk})"


class Anonymization(ImmutableModel):
    """Proof that an account was anonymized. Only a hash of the old handle is kept, so the
    hash-chained journal (which stores handles as written) can still be mapped to the
    account's current handle without ever publishing the old one."""

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="anonymization")
    old_handle_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ImmutableModel.Meta):
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Anonymization({self.user_id})"
