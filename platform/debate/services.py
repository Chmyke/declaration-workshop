"""Arguments and mandatory reformulation: to contest an argument (or a rationale), a member
first restates it in words its author accepts. The clock is always a parameter."""

from datetime import datetime

from accounts.services import can_write, check_transcript, party_pk
from amendments.models import Amendment, AmendmentRevision
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from journal.services import record

from .models import Argument, ArgumentRevision, Reformulation
from .rules import MAX_REFUSALS, REFORMULATION_TIMEOUT

DEBATABLE = (Amendment.OPEN, Amendment.UNDER_REVIEW)
# Reformulation states that unlock contesting the exact revision they target.
UNLOCKING = (Reformulation.ACCEPTED, Reformulation.UPHELD)


def _target_filter(target) -> dict:
    """ORM filter selecting reformulations aimed at `target` (an ArgumentRevision or an
    AmendmentRevision)."""
    if isinstance(target, ArgumentRevision):
        return {"target_argument_revision": target}
    if isinstance(target, AmendmentRevision):
        return {"target_rationale_revision": target}
    raise TypeError("A target is an ArgumentRevision or an AmendmentRevision.")


def _target_label(target) -> str:
    return "argument_revision" if isinstance(target, ArgumentRevision) else "rationale_revision"


def _target_amendment(target) -> Amendment:
    if isinstance(target, ArgumentRevision):
        return target.argument.amendment
    return target.amendment


def target_author(target):
    """The member whose text `target` is."""
    if isinstance(target, ArgumentRevision):
        return target.argument.author
    return target.amendment.author


def decider_of(target):
    """Who answers a reformulation of `target`: its author, or the responsible human when
    the author is an AI account."""
    author = target_author(target)
    if author.kind == "ai":
        return author.responsible
    return author


def _check_debatable(amendment):
    if amendment.state not in DEBATABLE:
        raise ValidationError(_("This amendment is not open to debate."))


def _is_counterparty(contester, target) -> bool:
    """True iff `contester` is not on the side of whoever wrote or answers for `target`."""
    decider = decider_of(target)
    parties = {party_pk(target_author(target))}
    if decider is not None:
        parties.add(party_pk(decider))
    return party_pk(contester) not in parties


def can_contest(contester, target) -> bool:
    """True iff `contester` has an accepted (or committee-upheld) reformulation of this very
    revision, made from the other side of the debate. A new revision of the argument starts
    over."""
    return (
        _is_counterparty(contester, target)
        and Reformulation.objects.filter(
            contester=contester, state__in=UNLOCKING, **_target_filter(target)
        ).exists()
    )


def can_reformulate(contester, target) -> bool:
    """A reformulation makes sense for a writer on the other side of the debate (never the
    text's author, whoever answers for it, or an account of the same human), who cannot
    contest it yet."""
    if not can_write(contester) or not _is_counterparty(contester, target):
        return False
    return not can_contest(contester, target)


def reformulate(contester, target, body, transcript=None) -> Reformulation:
    if not can_write(contester):
        raise PermissionDenied
    if not _is_counterparty(contester, target):
        raise PermissionDenied
    check_transcript(contester, transcript)
    if can_contest(contester, target):
        raise ValidationError(_("You can already contest this text."))
    if not (body or "").strip():
        raise ValidationError(_("A reformulation cannot be empty."))
    amendment = _target_amendment(target)
    with transaction.atomic():
        # Serialize concurrent reformulations by locking the amendment row.
        amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
        _check_debatable(amendment)
        filters = _target_filter(target)
        if Reformulation.objects.filter(
            contester=contester, state=Reformulation.PENDING, **filters
        ).exists():
            raise ValidationError(_("You already have a pending reformulation of this text."))
        reformulation = Reformulation.objects.create(
            contester=contester, body=body, transcript=transcript, **filters
        )
        record(
            "debate.reformulated",
            contester,
            {
                "reformulation": reformulation.pk,
                "target_kind": _target_label(target),
                "target": target.pk,
            },
        )
    return reformulation


def decide_reformulation(reformulation, decider, accept: bool) -> Reformulation:
    target = reformulation.target
    expected = decider_of(target)
    if expected is None or decider.pk != expected.pk or not can_write(decider):
        raise PermissionDenied
    with transaction.atomic():
        reformulation = Reformulation.objects.select_for_update().get(pk=reformulation.pk)
        if reformulation.state != Reformulation.PENDING:
            raise ValidationError(_("This reformulation has already been decided."))
        reformulation.state = Reformulation.ACCEPTED if accept else Reformulation.REFUSED
        reformulation.decided_at = timezone.now()
        reformulation.save(update_fields=["state", "decided_at"])
        record(
            "debate.reformulation_decided",
            decider,
            {"reformulation": reformulation.pk, "accepted": bool(accept)},
        )
    return reformulation


def post_argument(author, amendment, side, body, contests=None, transcript=None) -> Argument:
    if not can_write(author):
        raise PermissionDenied
    check_transcript(author, transcript)
    if side not in Argument.SIDES:
        raise ValidationError(_("Unknown side."))
    if not (body or "").strip():
        raise ValidationError(_("An argument cannot be empty."))
    fields = {}
    if contests is not None:
        if not can_contest(author, contests):
            raise PermissionDenied
        if _target_amendment(contests).pk != amendment.pk:
            raise ValidationError(_("The contested text belongs to another amendment."))
        key = "contests" if isinstance(contests, ArgumentRevision) else "contests_rationale"
        fields[key] = contests
    with transaction.atomic():
        amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
        _check_debatable(amendment)
        argument = Argument.objects.create(amendment=amendment, side=side, author=author, **fields)
        ArgumentRevision.objects.create(
            argument=argument, number=1, body=body, transcript=transcript
        )
        payload = {"argument": argument.pk, "amendment": amendment.pk, "side": side}
        if contests is not None:
            payload["contests_kind"] = _target_label(contests)
            payload["contests"] = contests.pk
        record("debate.argued", author, payload)
    return argument


def revise_argument(argument, author, body, transcript=None) -> ArgumentRevision:
    """Author only: add a new revision. Earlier acceptances stay bound to earlier revisions."""
    if author.pk != argument.author_id:
        raise PermissionDenied
    check_transcript(author, transcript)
    if not (body or "").strip():
        raise ValidationError(_("An argument cannot be empty."))
    with transaction.atomic():
        amendment = Amendment.objects.select_for_update().get(pk=argument.amendment_id)
        _check_debatable(amendment)
        revision = ArgumentRevision.objects.create(
            argument=argument,
            number=argument.latest_revision.number + 1,
            body=body,
            transcript=transcript,
        )
        record(
            "debate.argument_revised",
            author,
            {"argument": argument.pk, "revision": revision.number},
        )
    return revision


def needs_escalation(contester, target, now: datetime) -> bool:
    """True if a pending reformulation has waited REFORMULATION_TIMEOUT, or MAX_REFUSALS
    were refused."""
    rows = Reformulation.objects.filter(contester=contester, **_target_filter(target))
    if rows.filter(state=Reformulation.PENDING, created_at__lte=now - REFORMULATION_TIMEOUT):
        return True
    return rows.filter(state=Reformulation.REFUSED).count() >= MAX_REFUSALS


def _escalate(reformulation, reason) -> Reformulation:
    reformulation.state = Reformulation.ESCALATED
    reformulation.save(update_fields=["state"])
    record(
        "debate.escalated",
        reformulation.contester,
        {
            "reformulation": reformulation.pk,
            "target_kind": _target_label(reformulation.target),
            "reason": reason,
        },
    )
    return reformulation


def _due_for_escalation(rows: list[Reformulation], now: datetime):
    """(reformulation, reason) to escalate among the rows of one (contester, target) pair,
    or None: nothing while one is escalated or able to contest; else the timed-out pending
    one, or the most recent refused one after MAX_REFUSALS refusals."""
    states = {row.state for row in rows}
    if Reformulation.ESCALATED in states or states & set(UNLOCKING):
        return None
    deadline = now - REFORMULATION_TIMEOUT
    for row in sorted(rows, key=lambda r: (r.created_at, r.pk)):
        if row.state == Reformulation.PENDING and row.created_at <= deadline:
            return row, "timeout"
    refused = [row for row in rows if row.state == Reformulation.REFUSED]
    if len(refused) < MAX_REFUSALS:
        return None
    return max(refused, key=lambda r: (r.created_at, r.pk)), "refusals"


def escalate_due(now: datetime) -> list[Reformulation]:
    """Escalate every overdue case once: the timed-out pending reformulation, or the most
    recent refused one after MAX_REFUSALS refusals. Safe to run repeatedly.

    Each case runs in its own transaction (lock its rows, then journal), so no row lock is
    ever requested after a journal write: see the locking discipline in committee.services."""
    pairs = {
        (r.contester_id, r.target_argument_revision_id, r.target_rationale_revision_id)
        for r in Reformulation.objects.filter(
            state__in=[Reformulation.PENDING, Reformulation.REFUSED]
        ).select_related("target_argument_revision__argument__amendment")
        if _target_amendment(r.target).state in DEBATABLE
    }
    escalated: list[Reformulation] = []
    for contester_id, arg_rev_id, rat_rev_id in sorted(pairs, key=repr):
        with transaction.atomic():
            rows = list(
                Reformulation.objects.select_for_update()
                .filter(
                    contester_id=contester_id,
                    target_argument_revision_id=arg_rev_id,
                    target_rationale_revision_id=rat_rev_id,
                )
                .order_by("pk")
            )
            due = _due_for_escalation(rows, now)
            if due is not None:
                escalated.append(_escalate(*due))
    return escalated
