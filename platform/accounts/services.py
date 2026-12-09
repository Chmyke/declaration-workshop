"""Business logic for invitations and accounts."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Invitation, User
from .rules import KIND_AI, KIND_HUMAN, can_vote_or_support, can_write  # noqa: F401


def _require_committee(user: User) -> None:
    if not (user.is_authenticated and user.is_committee):
        raise PermissionDenied(_("Committee members only."))


def create_invitation(inviter: User, email: str) -> Invitation:
    _require_committee(inviter)
    return Invitation.objects.create(email=email, invited_by=inviter)


def _check_handle_free(public_handle: str) -> None:
    if User.objects.filter(public_handle=public_handle).exists():
        raise ValidationError({"public_handle": _("This handle is already taken.")})


@transaction.atomic
def accept_invitation(
    token: str,
    public_handle: str,
    display_name: str,
    password: str,
    accept_licence: bool,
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
    return user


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
