"""Proposing, revising, withdrawing and supporting amendments."""

from accounts.services import can_vote_or_support, can_write, check_transcript, party_pk
from declaration.services import current_version
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_slug
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _
from journal.services import record

from .models import Amendment, AmendmentRevision, FoundingItem, Support
from .signals import amendment_withdrawn

REVISABLE = (Amendment.OPEN, Amendment.NEEDS_UPDATE)
SUPPORTABLE = (Amendment.OPEN, Amendment.UNDER_REVIEW)


def _check_content(kind, title, body, position, rationale):
    if not (rationale or "").strip():
        raise ValidationError(_("A rationale is required."))
    if kind in (Amendment.MODIFY, Amendment.CREATE) and not (
        (title or "").strip() and (body or "").strip()
    ):
        raise ValidationError(_("A title and a body are required."))
    if kind in (Amendment.CREATE, Amendment.MOVE) and position is None:
        raise ValidationError(_("A position is required."))


def _check_target(kind, target_version):
    if kind == Amendment.CREATE:
        if target_version is not None:
            raise ValidationError(_("A new article has no target version."))
        return
    if target_version is None:
        raise ValidationError(_("A target version is required."))
    if current_version(target_version.article).pk != target_version.pk:
        raise ValidationError(_("The target is no longer the current version of the article."))


def _clean_revision_fields(kind, title, body, position):
    """Drop the fields a kind does not carry."""
    if kind == Amendment.DELETE:
        return "", "", None
    if kind == Amendment.MOVE:
        return "", "", position
    if kind == Amendment.MODIFY:
        return title, body, None
    return title, body, position


def propose(
    author, kind, target_version, title, body, position, rationale, transcript=None
) -> Amendment:
    if not can_write(author):
        raise PermissionDenied
    check_transcript(author, transcript)
    if kind == Amendment.FOUNDING:
        raise ValidationError(_("Use propose_founding for a founding amendment."))
    if kind not in Amendment.KINDS:
        raise ValidationError(_("Unknown amendment kind."))
    _check_target(kind, target_version)
    _check_content(kind, title, body, position, rationale)
    title, body, position = _clean_revision_fields(kind, title, body, position)
    with transaction.atomic():
        amendment = Amendment.objects.create(
            kind=kind, target_version=target_version, author=author
        )
        AmendmentRevision.objects.create(
            amendment=amendment,
            number=1,
            proposed_title=title,
            proposed_body=body,
            proposed_position=position,
            rationale=rationale,
            transcript=transcript,
        )
        record("amendment.proposed", author, {"amendment": amendment.pk, "kind": kind})
    return amendment


def propose_founding(author, items: list[dict], rationale: str) -> Amendment:
    """Committee only: create the first articles of the declaration in one amendment."""
    if not (can_write(author) and author.is_committee):
        raise PermissionDenied
    if not items:
        raise ValidationError(_("A founding amendment needs at least one article."))
    if not (rationale or "").strip():
        raise ValidationError(_("A rationale is required."))
    keys = [item["key"] for item in items]
    try:
        for key in keys:
            validate_slug(key)
    except ValidationError:
        raise ValidationError(_("Article keys must be slugs (letters, digits, - and _).")) from None
    if len(set(keys)) != len(keys):
        raise ValidationError(_("Article keys must be unique."))
    with transaction.atomic():
        amendment = Amendment.objects.create(kind=Amendment.FOUNDING, author=author)
        AmendmentRevision.objects.create(amendment=amendment, number=1, rationale=rationale)
        for item in items:
            FoundingItem.objects.create(
                amendment=amendment,
                key=item["key"],
                position=item["position"],
                title=item["title"],
                body=item["body"],
            )
        record(
            "amendment.proposed",
            author,
            {"amendment": amendment.pk, "kind": Amendment.FOUNDING, "articles": len(items)},
        )
    return amendment


def _require_author(amendment, author):
    if author.pk != amendment.author_id:
        raise PermissionDenied


def _new_revision(amendment, transcript=None, **fields) -> AmendmentRevision:
    """Copy the latest revision, apply `fields`, validate for the amendment's kind."""
    allowed = {"title", "body", "position", "rationale"}
    if set(fields) - allowed:
        raise ValidationError(_("Unknown field."))
    check_transcript(amendment.author, transcript)
    last = amendment.latest_revision
    title = fields.get("title", last.proposed_title)
    body = fields.get("body", last.proposed_body)
    position = fields.get("position", last.proposed_position)
    rationale = fields.get("rationale", last.rationale)
    if amendment.kind == Amendment.FOUNDING:
        title, body, position = "", "", None
        if not (rationale or "").strip():
            raise ValidationError(_("A rationale is required."))
    else:
        _check_content(amendment.kind, title, body, position, rationale)
        title, body, position = _clean_revision_fields(amendment.kind, title, body, position)
    return AmendmentRevision.objects.create(
        amendment=amendment,
        number=last.number + 1,
        proposed_title=title,
        proposed_body=body,
        proposed_position=position,
        rationale=rationale,
        transcript=transcript,
    )


def revise(amendment, author, transcript=None, **fields) -> AmendmentRevision:
    _require_author(amendment, author)
    with transaction.atomic():
        amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
        if amendment.state not in REVISABLE:
            raise ValidationError(_("This amendment can no longer be revised."))
        revision = _new_revision(amendment, transcript, **fields)
        record(
            "amendment.revised",
            author,
            {"amendment": amendment.pk, "revision": revision.number},
        )
    return revision


def withdraw(amendment, author) -> Amendment:
    _require_author(amendment, author)
    with transaction.atomic():
        amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
        if amendment.state not in (*REVISABLE, Amendment.UNDER_REVIEW):
            raise ValidationError(_("This amendment can no longer be withdrawn."))
        amendment.state = Amendment.WITHDRAWN
        amendment.save(update_fields=["state"])
        # Receivers may lock and write; ours must come before this function's own record().
        amendment_withdrawn.send(sender=Amendment, amendment=amendment)
        record("amendment.withdrawn", author, {"amendment": amendment.pk})
    return amendment


def update_to_current(amendment, author, transcript=None, **fields) -> AmendmentRevision:
    """Re-aim a `needs_update` amendment at the article's current version."""
    _require_author(amendment, author)
    with transaction.atomic():
        amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
        if amendment.state != Amendment.NEEDS_UPDATE:
            raise ValidationError(_("This amendment does not need an update."))
        if amendment.target_version is None:
            raise ValidationError(_("This amendment has no target version."))
        amendment.target_version = current_version(amendment.target_version.article)
        revision = _new_revision(amendment, transcript, **fields)
        amendment.state = Amendment.OPEN
        amendment.save(update_fields=["state", "target_version"])
        record(
            "amendment.updated",
            author,
            {"amendment": amendment.pk, "revision": revision.number},
        )
    return revision


def can_support(amendment, user) -> bool:
    """True iff `support(amendment, user)` would be allowed, ignoring an existing support."""
    return (
        can_vote_or_support(user)
        and party_pk(user) != party_pk(amendment.author)
        and amendment.state in SUPPORTABLE
    )


def support(amendment, user) -> Support:
    """The author's party (the author, or the responsible human of an AI author) does not
    support its own amendment."""
    if not can_vote_or_support(user) or party_pk(user) == party_pk(amendment.author):
        raise PermissionDenied
    try:
        with transaction.atomic():
            amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
            if amendment.state not in SUPPORTABLE:
                raise ValidationError(_("This amendment cannot be supported."))
            result = Support.objects.create(amendment=amendment, user=user)
            record("amendment.supported", user, {"amendment": amendment.pk})
    except IntegrityError:
        # Only a concurrent duplicate support (unique_support) is expected here.
        if not Support.objects.filter(amendment_id=amendment.pk, user_id=user.pk).exists():
            raise
        raise ValidationError(_("You already support this amendment.")) from None
    return result
