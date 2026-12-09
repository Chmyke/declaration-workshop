from functools import wraps

from accounts.services import can_write, resolve_actor, resolve_transcript
from declaration.models import Article
from declaration.services import current_version
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from features.services import require_module

from . import services
from .forms import ProposalForm, RevisionForm
from .models import Amendment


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


@require_module("amendments")
def article_amendments(request, key):
    article = get_object_or_404(Article, key=key)
    amendments = Amendment.objects.filter(target_version__article=article).select_related("author")
    return render(
        request,
        "amendments/list.html",
        {"article": article, "amendments": amendments},
    )


@require_module("amendments")
def detail(request, pk):
    amendment = get_object_or_404(
        Amendment.objects.select_related("author", "target_version__article"), pk=pk
    )
    user = request.user
    return render(
        request,
        "amendments/detail.html",
        {
            "amendment": amendment,
            "revisions": amendment.revisions.select_related("transcript").order_by("number"),
            "founding_items": amendment.founding_items.all(),
            "support_count": amendment.supports.count(),
            "is_author": user.is_authenticated
            and user.pk in (amendment.author_id, amendment.author.responsible_id),
            "author_is_ai": amendment.author.kind == "ai",
            "errors": request.session.pop("amendment_errors", []),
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
    return _post_action(request, pk, services.support)
