"""Business logic for invitations and accounts."""

import hashlib

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from journal.services import record

from .models import Anonymization, Invitation, Transcript, User
from .rules import (  # noqa: F401
    KIND_AI,
    KIND_HUMAN,
    STANCES,
    can_vote_or_support,
    can_write,
    party_pk,
)


def _require_committee(user: User) -> None:
    if not (user.is_authenticated and user.is_committee):
        raise PermissionDenied(_("Committee members only."))


def create_invitation(inviter: User, email: str) -> Invitation:
    _require_committee(inviter)
    return Invitation.objects.create(email=email, invited_by=inviter)


ANONYMOUS_HANDLE_PREFIX = "anon-"  # reserved for anonymized accounts


def handle_hash(public_handle: str) -> str:
    """SHA-256 hex digest identifying a handle without publishing it."""
    return hashlib.sha256(public_handle.encode("utf-8")).hexdigest()


def _check_handle_free(public_handle: str) -> None:
    # A handle of an anonymized account stays reserved: journal entries written under it
    # are mapped to that account by hash, so a newcomer must not inherit them.
    if (
        public_handle.startswith(ANONYMOUS_HANDLE_PREFIX)
        or User.objects.filter(public_handle=public_handle).exists()
        or Anonymization.objects.filter(old_handle_hash=handle_hash(public_handle)).exists()
    ):
        raise ValidationError({"public_handle": _("This handle is already taken.")})


@transaction.atomic
def accept_invitation(
    token: str,
    public_handle: str,
    display_name: str,
    password: str,
    accept_licence: bool,
    stance: int | None = None,
) -> User:
    invitation = Invitation.objects.select_for_update().filter(token=token).first()
    if invitation is None or invitation.accepted_at is not None:
        raise ValidationError(_("This invitation is invalid or already used."))
    if invitation.is_expired:
        raise ValidationError(_("This invitation has expired."))
    if not accept_licence:
        raise ValidationError(_("You must accept the CC BY-SA 4.0 contribution licence."))
    _check_handle_free(public_handle)

    now = timezone.now()
    user = User(
        public_handle=public_handle,
        display_name=display_name,
        kind=KIND_HUMAN,
        email=invitation.email,
        licence_accepted_at=now,
    )
    user.full_clean(exclude=["password", "username"])
    validate_password(password, user)
    user.set_password(password)
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        raise ValidationError({"public_handle": _("This handle is already taken.")}) from None
    invitation.accepted_at = now
    invitation.save(update_fields=["accepted_at"])
    if stance is not None:
        user = set_stance(user, stance)
    return user


@transaction.atomic
def set_stance(user: User, stance: int | None) -> User:
    """Declare, change or withdraw (None) the public stance of a human account.

    Journaled only when the value really changes. The row is locked before the journal is
    written, like every other service that records an event."""
    if user.kind != KIND_HUMAN:
        raise ValidationError(_("An AI account cannot declare a stance."))
    if stance is not None and (
        isinstance(stance, bool) or stance not in {value for value, _label in STANCES}
    ):
        raise ValidationError({"stance": _("Unknown stance.")})
    locked = User.objects.select_for_update().get(pk=user.pk)
    old = locked.stance
    if old != stance:
        locked.stance = stance
        locked.save(update_fields=["stance"])
        record("account.stance_changed", locked, {"user": locked.pk, "old": old, "new": stance})
    return locked


@transaction.atomic
def create_ai_account(
    creator: User,
    ai_system: str,
    ai_version: str,
    responsible: User,
    public_handle: str,
) -> User:
    _require_committee(creator)
    if responsible.kind != KIND_HUMAN:
        raise ValidationError({"responsible": _("The responsible account must be human.")})
    _check_handle_free(public_handle)
    user = User(
        public_handle=public_handle,
        display_name=f"{ai_system} {ai_version}".strip(),
        kind=KIND_AI,
        ai_system=ai_system,
        ai_version=ai_version,
        responsible=responsible,
        # Accepted by the responsible human on the AI's behalf.
        licence_accepted_at=timezone.now(),
    )
    user.set_unusable_password()
    user.full_clean(exclude=["username"])
    user.save()
    return user


@transaction.atomic
def add_transcript(uploader: User, ai_account: User, content: str) -> Transcript:
    """Publish the transcript behind an AI account's contribution; only its responsible
    human may upload it."""
    if ai_account.kind != KIND_AI or uploader.pk != ai_account.responsible_id:
        raise PermissionDenied
    if not (content or "").strip():
        raise ValidationError(_("A transcript cannot be empty."))
    transcript = Transcript.objects.create(
        ai_account=ai_account, uploaded_by=uploader, content=content
    )
    record(
        "accounts.transcript_added",
        uploader,
        {"transcript": transcript.pk, "ai_account": ai_account.pk},
    )
    return transcript


def check_transcript(author: User, transcript: Transcript | None) -> None:
    """An AI account's contribution needs one of its own transcripts; a human's has none."""
    if author.kind == KIND_AI:
        if transcript is None or transcript.ai_account_id != author.pk:
            raise ValidationError(_("A contribution by an AI account needs its own transcript."))
    elif transcript is not None:
        raise ValidationError(_("Only an AI account's contribution carries a transcript."))


def resolve_actor(user: User, actor_id) -> User:
    """The account `user` writes as: themselves, or an AI account they are responsible for."""
    if actor_id in (None, "") or str(actor_id) == str(user.pk):
        return user
    ai = User.objects.filter(pk=actor_id, kind=KIND_AI).first() if str(actor_id).isdigit() else None
    if ai is None or ai.responsible_id != user.pk:
        raise PermissionDenied
    return ai


def resolve_transcript(user: User, actor: User, transcript_id, content: str) -> Transcript | None:
    """The transcript to attach for `actor`: freshly uploaded `content`, or one already
    published for that AI account. None for a human actor (the service then checks)."""
    if actor.kind != KIND_AI:
        return None
    if (content or "").strip():
        return add_transcript(user, actor, content)
    if transcript_id:
        found = None
        if str(transcript_id).isdigit():
            found = Transcript.objects.filter(pk=transcript_id, ai_account=actor).first()
        if found is None:
            raise ValidationError(_("Unknown transcript."))
        return found
    return None
