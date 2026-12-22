"""Reasoned masking of contributions and anonymization of accounts.

Masking hides a contribution from public pages; the row is kept (the journal and the
archive hash chain must stay verifiable). The committee decides with the same quorum and
majority rule as every other decision, and the contribution's author does not vote."""

import secrets
import string
from collections.abc import Mapping
from typing import NamedTuple

from accounts.models import Anonymization, Invitation, Transcript, User
from accounts.services import ANONYMOUS_HANDLE_PREFIX, handle_hash, party_pk
from amendments.models import Amendment
from committee.models import allow_signatories
from committee.rules import tally
from committee.services import cancel_review_on_masking, require_committee
from debate.models import Argument, Reformulation
from declaration.models import Article
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils.translation import gettext as _
from journal.models import JournalEntry
from journal.narrate import sentence
from journal.services import record

from . import models
from .models import Masking

# Contributions only: an adopted article version is the declaration itself.
# A masked amendment in one of these states is closed as rejected.
NON_TERMINAL = (Amendment.OPEN, Amendment.UNDER_REVIEW, Amendment.NEEDS_UPDATE)
MASKABLE = (Amendment, Argument, Reformulation, Transcript)
ANONYMOUS_NAME = "Anonymous contributor"
HANDLE_SUFFIX_LENGTH = 8
_HANDLE_ALPHABET = string.ascii_lowercase + string.digits


def _content_type(obj) -> ContentType:
    return ContentType.objects.get_for_model(type(obj))


def _require_maskable(obj) -> None:
    if not isinstance(obj, MASKABLE):
        raise ValidationError(_("This content cannot be masked."))


def _author_parties(obj) -> set[int]:
    """The humans answering for the contribution: they are recused from masking it."""
    if isinstance(obj, Transcript):
        accounts = [obj.uploaded_by, obj.ai_account]
    elif isinstance(obj, Reformulation):
        accounts = [obj.contester]
    else:
        accounts = [obj.author]
    return {party_pk(account) for account in accounts}


def is_masked(obj) -> bool:
    return isinstance(obj, MASKABLE) and models.is_masked(obj)


def masked_notice(obj) -> str:
    """The public replacement text of a masked contribution, or "" when it is not masked."""
    if not isinstance(obj, MASKABLE):
        return ""
    reason = (
        Masking.objects.filter(content_type=_content_type(obj), object_id=obj.pk)
        .values_list("reason", flat=True)
        .first()
    )
    return "" if reason is None else _("Masked content: %(reason)s") % {"reason": reason}


def mask(obj, votes: Mapping[User, bool], reason: str) -> Masking:
    """Mask `obj` if the committee `votes` (member -> in favour) approve.

    Raises QuorumNotReached below 3 votes, ValidationError when the vote fails, the reason
    is empty, the object cannot be masked or is already masked, and PermissionDenied when a
    voter is not a human committee member or is on the author's side."""
    _require_maskable(obj)
    if not (reason or "").strip():
        raise ValidationError(_("A reason is required."))
    parties = _author_parties(obj)
    for member in votes:
        require_committee(member)
        if party_pk(member) in parties:
            raise PermissionDenied
    if not tally(list(votes.values())):
        raise ValidationError(_("The committee did not approve the masking."))
    content_type = _content_type(obj)
    extra: dict = {}
    try:
        with transaction.atomic():
            if isinstance(obj, Amendment):
                # Lock order of the committee: article, amendment, then reviews.
                if obj.target_version_id is not None:
                    Article.objects.select_for_update().get(pk=obj.target_version.article_id)
                locked = Amendment.objects.select_for_update().get(pk=obj.pk)
            if Masking.objects.filter(content_type=content_type, object_id=obj.pk).exists():
                raise ValidationError(_("This content is already masked."))
            masking = Masking.objects.create(
                content_type=content_type, object_id=obj.pk, reason=reason
            )
            with allow_signatories():
                masking.decided_by.set([member for member, approve in votes.items() if approve])
            if isinstance(obj, Amendment):
                cancel_review_on_masking(obj)
                if locked.state in NON_TERMINAL:
                    locked.state = Amendment.REJECTED
                    locked.save(update_fields=["state"])
                    extra["amendment_state"] = Amendment.REJECTED
            record(
                "moderation.masked",
                None,
                {
                    "content_type": f"{content_type.app_label}.{content_type.model}",
                    "id": obj.pk,
                    "reason": reason,
                    "approvals": sum(1 for approve in votes.values() if approve),
                    "votes": len(votes),
                    **extra,
                },
            )
    except IntegrityError:
        # Only a concurrent masking of the same object is expected here.
        if not Masking.objects.filter(content_type=content_type, object_id=obj.pk).exists():
            raise
        raise ValidationError(_("This content is already masked.")) from None
    return masking


class MaskedNotice(NamedTuple):
    kind: str
    object_id: int
    reason: str
    date: str


def masked_notices() -> list[MaskedNotice]:
    """Every masking, oldest first: what the public archive records in place of the content."""
    return [
        MaskedNotice(
            masking.content_type.model,
            masking.object_id,
            masking.reason,
            f"{masking.created_at:%Y-%m-%d}",
        )
        for masking in Masking.objects.select_related("content_type")
    ]


# Anonymization


def _new_anonymous_handle() -> str:
    while True:
        suffix = "".join(secrets.choice(_HANDLE_ALPHABET) for _i in range(HANDLE_SUFFIX_LENGTH))
        handle = ANONYMOUS_HANDLE_PREFIX + suffix
        if not User.objects.filter(public_handle=handle).exists():
            return handle


def anonymize(user: User, requested_by: User) -> User:
    """Replace the identity of `user`; their contributions stay, under the new handle.

    Allowed for the user themselves or a human committee member. The journal never records
    the old handle or name: only a hash is kept (`Anonymization`) so earlier entries, which
    cannot be rewritten, are displayed under the current handle."""
    if requested_by.pk != user.pk:
        require_committee(requested_by)
    elif not requested_by.is_authenticated:
        raise PermissionDenied
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        if Anonymization.objects.filter(user=user).exists():
            raise ValidationError(_("This account is already anonymous."))
        Anonymization.objects.create(user=user, old_handle_hash=handle_hash(user.public_handle))
        handle = _new_anonymous_handle()
        user.public_handle = handle
        user.username = handle
        user.display_name = ANONYMOUS_NAME
        user.first_name = user.last_name = ""
        if user.email:
            Invitation.objects.filter(email__iexact=user.email, accepted_at__isnull=False).update(
                email=""
            )
        user.email = ""
        user.last_seen_at = None
        user.set_unusable_password()
        if user.stance is not None:
            # The map reads the stance live: journal its removal like any other change,
            # under the new handle so the old one is never written.
            record(
                "account.stance_changed", user, {"user": user.pk, "old": user.stance, "new": None}
            )
            user.stance = None
        user.save()
        actor = user if requested_by.pk == user.pk else requested_by
        record("account.anonymized", actor, {"user": user.pk, "handle": handle})
    return user


def handle_map() -> dict[str, str]:
    """Hash of an old handle -> the account's current handle, for stored handles."""
    return {
        row.old_handle_hash: row.user.public_handle
        for row in Anonymization.objects.select_related("user")
    }


def displayed_handle(stored: str, mapping: dict[str, str]) -> str:
    """The handle to show for a handle stored in a journal entry."""
    return mapping.get(handle_hash(stored), stored) if stored else stored


class JournalRow(NamedTuple):
    entry: JournalEntry
    handle: str  # the actor handle to display
    sentence: str  # the plain reading of the entry


def journal_rows(entries) -> list[JournalRow]:
    """Entries as shown in the public journal: stored handles of anonymized accounts are read
    as their current handle, in the raw fields and in the plain reading alike."""
    mapping = handle_map()
    entries = list(entries)
    handles = {
        entry.actor_handle: displayed_handle(entry.actor_handle, mapping) for entry in entries
    }
    return [
        JournalRow(entry, handles[entry.actor_handle], sentence(entry, handles))
        for entry in entries
    ]


# Public pages of the objects a journal entry can name, by payload field or masked type.
_OBJECT_PAGES = {"amendment": "amendment_detail", "transcript": "transcript_detail"}
_MASKED_PAGES = {
    "amendments.amendment": "amendment_detail",
    "accounts.transcript": "transcript_detail",
}


def object_url(entry: JournalEntry) -> str | None:
    """The public page of what `entry` is about, or None when it has none (arguments and
    reformulations are read on their amendment's page, which the entry does not name)."""
    payload = entry.payload
    if entry.event == "moderation.masked":
        name, pk = _MASKED_PAGES.get(payload.get("content_type")), payload.get("id")
    else:
        field = next((field for field in _OBJECT_PAGES if field in payload), None)
        name, pk = _OBJECT_PAGES.get(field), payload.get(field)
    if name is None or not isinstance(pk, int):
        return None
    return reverse(name, args=[pk])


class ChangeLine(NamedTuple):
    row: JournalRow
    object_url: str | None
    is_new: bool  # recorded after the reader's previous visit


def change_lines(entries, previous_visit) -> list[ChangeLine]:
    """Journal entries as lines of "what changed"; with no previous visit nothing is new."""
    return [
        ChangeLine(
            row,
            object_url(row.entry),
            previous_visit is not None and row.entry.created_at > previous_visit,
        )
        for row in journal_rows(entries)
    ]


def changes_since(moment, limit: int) -> list[ChangeLine]:
    """The `limit` latest changes recorded after `moment`, newest first. They are all new to
    the reader, so none is marked."""
    entries = JournalEntry.objects.filter(created_at__gt=moment).order_by("-seq")[:limit]
    return change_lines(entries, None)
