from functools import wraps

from accounts.services import can_vote_or_support
from amendments.models import Amendment
from debate.models import Reformulation
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from features.services import require_module

from . import services
from .models import Review
from .rules import QuorumNotReached, StaleAmendment

ERRORS_KEY = "committee_errors"


def committee_required(view):
    """403 for visitors and for members outside the committee."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not _is_member(user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def _is_member(user) -> bool:
    return bool(user.is_authenticated and user.is_committee and can_vote_or_support(user))


def _messages(exc) -> list[str]:
    return exc.messages if isinstance(exc, ValidationError) else [str(exc)]


def _run(request, action, redirect_to):
    """Run a service call; show expected refusals on the target page, let 403 propagate."""
    try:
        action()
    except (ValidationError, QuorumNotReached, StaleAmendment) as exc:
        request.session[ERRORS_KEY] = _messages(exc)
    return redirect(*redirect_to)


@require_module("committee")
@committee_required
def dashboard(request):
    return render(
        request,
        "committee/dashboard.html",
        {
            "amendments": Amendment.objects.filter(state=Amendment.OPEN).select_related("author"),
            "reviews": Review.objects.filter(closed_at__isnull=True).select_related("amendment"),
            "reformulations": Reformulation.objects.filter(state=Reformulation.ESCALATED),
        },
    )


@require_module("committee")
@require_POST
@committee_required
def open_review(request, pk):
    amendment = get_object_or_404(Amendment, pk=pk)
    try:
        review = services.open_review(amendment, request.user)
    except ValidationError as exc:
        request.session[ERRORS_KEY] = _messages(exc)
        return redirect("committee_dashboard")
    return redirect("committee_review", pk=review.pk)


@require_module("committee")
def review(request, pk):
    review = get_object_or_404(Review.objects.select_related("amendment__author"), pk=pk)
    user = request.user
    is_member = _is_member(user)
    return render(
        request,
        "committee/review.html",
        {
            "review": review,
            "amendment": review.amendment,
            "votes": review.votes.select_related("member"),
            "response": getattr(review, "response", None),
            "is_member": is_member,
            "can_vote": is_member
            and review.is_open
            and review.amendment.state == Amendment.UNDER_REVIEW
            and user.pk not in services.conflicted_pks(review.amendment),
            "errors": request.session.pop(ERRORS_KEY, []),
        },
    )


@require_module("committee")
@require_POST
@committee_required
def vote(request, pk):
    review = get_object_or_404(Review, pk=pk)
    approve = request.POST.get("approve") == "1"
    return _run(
        request,
        lambda: services.cast_vote(review, request.user, approve),
        ("committee_review", review.pk),
    )


@require_module("committee")
@require_POST
@committee_required
def close(request, pk):
    review = get_object_or_404(Review, pk=pk)
    return _run(
        request,
        lambda: services.close_review(review, request.user, request.POST.get("motivation", "")),
        ("committee_review", review.pk),
    )


@require_module("committee")
def arbitration(request, pk):
    reformulation = get_object_or_404(Reformulation, pk=pk)
    user = request.user
    is_member = _is_member(user)
    return render(
        request,
        "committee/arbitration.html",
        {
            "reformulation": reformulation,
            "votes": reformulation.arbitration_votes.select_related("member"),
            "arbitration": getattr(reformulation, "arbitration", None),
            "can_vote": is_member
            and reformulation.state == Reformulation.ESCALATED
            and user.pk not in services.recused_pks(reformulation),
            "errors": request.session.pop(ERRORS_KEY, []),
        },
    )


@require_module("committee")
@require_POST
@committee_required
def arbitration_vote(request, pk):
    reformulation = get_object_or_404(Reformulation, pk=pk)
    uphold = request.POST.get("uphold") == "1"
    return _run(
        request,
        lambda: services.cast_arbitration_vote(reformulation, request.user, uphold),
        ("committee_arbitration", reformulation.pk),
    )


@require_module("committee")
@require_POST
@committee_required
def arbitration_close(request, pk):
    reformulation = get_object_or_404(Reformulation, pk=pk)
    return _run(
        request,
        lambda: services.close_arbitration(
            reformulation, request.user, request.POST.get("motivation", "")
        ),
        ("committee_arbitration", reformulation.pk),
    )
