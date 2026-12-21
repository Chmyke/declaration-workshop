from functools import wraps

from accounts.services import can_write, resolve_actor, resolve_transcript
from core import moments
from core.http import is_htmx
from debate.positions import build_map
from declaration.models import Article
from declaration.services import current_version, word_diff
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from features.services import is_enabled, require_module

from . import services
from .forms import ProposalForm, RevisionForm
from .models import Amendment, AmendmentRevision
from .why import explain_state

LIST_PAGE_SIZE = 20


def writer_required(view):
    """403 for visitors and members who cannot write."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not can_write(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def _error_messages(exc):
    return exc.messages


def _listed(amendments):
    """Amendments as listed, newest first: author, target, supporter count, revisions newest
    first. The ordering is explicit: Meta.ordering does not apply to an aggregated query."""
    return (
        amendments.select_related("author", "target_version__article")
        .annotate(support_count=Count("supports"))
        .order_by("-created_at", "-id")
        .prefetch_related(
            Prefetch(
                "revisions",
                queryset=AmendmentRevision.objects.order_by("-number"),
                to_attr="revisions_newest_first",
            )
        )
    )


@require_module("amendments")
def article_amendments(request, key):
    article = get_object_or_404(Article, key=key)
    amendments = _listed(Amendment.objects.filter(target_version__article=article))
    return render(
        request,
        "amendments/list.html",
        {"article": article, "amendments": amendments},
    )


@require_module("amendments")
def amendment_list_all(request):
    """Every amendment, newest first, optionally filtered by state."""
    state = request.GET.get("state", "")
    if state not in Amendment.STATES:
        state = ""
    amendments = Amendment.objects.filter(state=state) if state else Amendment.objects.all()
    page = Paginator(_listed(amendments), LIST_PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "amendments/list_all.html",
        {"page": page, "state": state, "states": Amendment.STATES},
    )


def _support_context(amendment, user, errors=(), roll_from=None):
    """Context of the support fragment: counter, the member's own support, the button."""
    return {
        "amendment": amendment,
        "support_count": amendment.supports.count(),
        "supports": user.is_authenticated and amendment.supports.filter(user=user).exists(),
        "can_support": services.can_support(amendment, user),
        "support_errors": errors,
        "roll_from": roll_from,
    }


def _proposal_diffs(amendment, latest):
    """Word differences between the targeted version and the latest proposal (modify only)."""
    target = amendment.target_version
    if amendment.kind != Amendment.MODIFY or target is None or latest is None:
        return None, None
    return word_diff(target.title, latest.proposed_title), word_diff(
        target.body, latest.proposed_body
    )


@require_module("amendments")
def detail(request, pk):
    amendment = get_object_or_404(
        Amendment.objects.select_related("author__responsible", "target_version__article"), pk=pk
    )
    user = request.user
    revisions = list(amendment.revisions.select_related("transcript").order_by("number"))
    latest = revisions[-1] if revisions else None
    title_diff, body_diff = _proposal_diffs(amendment, latest)
    return render(
        request,
        "amendments/detail.html",
        {
            **_support_context(amendment, user),
            "revisions": revisions,
            "latest": latest,
            "title_diff": title_diff,
            "body_diff": body_diff,
            "founding_items": amendment.founding_items.all(),
            "state_why": explain_state(amendment),
            # People and bridges belong to the debate: no map while the debate is switched off.
            "position_map": build_map(amendment) if is_enabled("debate") else None,
            "is_author": user.is_authenticated
            and user.pk in (amendment.author_id, amendment.author.responsible_id),
            "author_is_ai": amendment.author.kind == "ai",
            "revisable": amendment.state in services.REVISABLE,
            "withdrawable": amendment.state in (*services.REVISABLE, Amendment.UNDER_REVIEW),
            "errors": request.session.pop("amendment_errors", []),
            "moment": moments.take(request),
        },
    )


@require_module("amendments")
@writer_required
def propose(request, key=None):
    article = get_object_or_404(Article, key=key) if key else None
    form = ProposalForm(
        request.POST or None,
        user=request.user,
        initial={"kind": "modify" if article else "create"},
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        target = current_version(article) if article else None
        try:
            with transaction.atomic():
                actor = resolve_actor(request.user, data["acting_as"])
                transcript = resolve_transcript(
                    request.user, actor, data["transcript"], data["transcript_content"]
                )
                amendment = services.propose(
                    actor,
                    data["kind"],
                    target,
                    data["title"],
                    data["body"],
                    data["position"],
                    data["rationale"],
                    transcript=transcript,
                )
        except ValidationError as exc:
            for message in _error_messages(exc):
                form.add_error(None, message)
        else:
            return redirect("amendment_detail", pk=amendment.pk)
    return render(request, "amendments/propose.html", {"form": form, "article": article})


@require_module("amendments")
@writer_required
def revise(request, pk):
    amendment = get_object_or_404(Amendment, pk=pk)
    last = amendment.latest_revision
    form = RevisionForm(
        request.POST or None,
        user=request.user,
        initial={
            "acting_as": amendment.author_id if amendment.author.kind == "ai" else "",
            "title": last.proposed_title,
            "body": last.proposed_body,
            "position": last.proposed_position,
            "rationale": last.rationale,
        },
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            with transaction.atomic():
                actor = resolve_actor(request.user, data["acting_as"])
                transcript = resolve_transcript(
                    request.user, actor, data["transcript"], data["transcript_content"]
                )
                action = (
                    services.update_to_current
                    if amendment.state == Amendment.NEEDS_UPDATE
                    else services.revise
                )
                action(
                    amendment,
                    actor,
                    transcript=transcript,
                    title=data["title"],
                    body=data["body"],
                    position=data["position"],
                    rationale=data["rationale"],
                )
        except ValidationError as exc:
            for message in _error_messages(exc):
                form.add_error(None, message)
        else:
            moments.remember(request, revised=True)
            return redirect("amendment_detail", pk=amendment.pk)
    return render(request, "amendments/revise.html", {"form": form, "amendment": amendment})


def _post_action(request, pk, action, acting_as=False):
    amendment = get_object_or_404(Amendment.objects.select_related("author"), pk=pk)
    try:
        # With `acting_as`, the responsible human may act as one of their AI accounts.
        actor = (
            resolve_actor(request.user, request.POST.get("acting_as"))
            if acting_as
            else request.user
        )
        action(amendment, actor)
    except ValidationError as exc:
        request.session["amendment_errors"] = _error_messages(exc)
    return redirect("amendment_detail", pk=amendment.pk)


@require_module("amendments")
@require_POST
@writer_required
def withdraw(request, pk):
    return _post_action(request, pk, services.withdraw, acting_as=True)


@require_module("amendments")
@require_POST
@writer_required
def support(request, pk):
    """Without htmx, redirect to the amendment; with htmx, answer the support fragment."""
    if not is_htmx(request):
        return _post_action(request, pk, services.support)
    amendment = get_object_or_404(Amendment.objects.select_related("author"), pk=pk)
    before = amendment.supports.count()
    errors = []
    try:
        services.support(amendment, request.user)
    except ValidationError as exc:
        errors = _error_messages(exc)
    amendment.refresh_from_db(fields=["state"])
    context = _support_context(amendment, request.user, errors)
    if context["support_count"] != before:
        context["roll_from"] = before
    return render(request, "amendments/_support.html", context)
