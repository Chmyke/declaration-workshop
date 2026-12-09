from accounts.services import can_write, resolve_actor, resolve_transcript
from amendments.models import Amendment, AmendmentRevision
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from features.services import require_module

from . import services
from .forms import ArgumentForm, DecisionForm, ReformulationForm
from .models import ArgumentRevision, Reformulation


def _back(request, amendment, errors=()):
    if errors:
        request.session["amendment_errors"] = list(errors)
    return redirect("amendment_detail", pk=amendment.pk)


def _require_writer(request):
    if not can_write(request.user):
        raise PermissionDenied


def _resolve_contest(value):
    """Turn "arg:<id>" / "rat:<id>" into a revision, or None when empty."""
    if not value:
        return None
    kind, _sep, raw = value.partition(":")
    if not raw.isdigit():
        raise ValidationError("Unknown contest target.")
    model = {"arg": ArgumentRevision, "rat": AmendmentRevision}.get(kind)
    if model is None:
        raise ValidationError("Unknown contest target.")
    obj = model.objects.filter(pk=int(raw)).first()
    if obj is None:
        raise ValidationError("Unknown contest target.")
    return obj


@require_module("debate")
@require_POST
def post_argument(request, pk):
    _require_writer(request)
    amendment = get_object_or_404(Amendment, pk=pk)
    form = ArgumentForm(request.POST, user=request.user)
    if not form.is_valid():
        return _back(request, amendment, [m for errs in form.errors.values() for m in errs])
    data = form.cleaned_data
    try:
        with transaction.atomic():
            actor = resolve_actor(request.user, data["acting_as"])
            transcript = resolve_transcript(
                request.user, actor, data["transcript"], data["transcript_content"]
            )
            services.post_argument(
                actor,
                amendment,
                data["side"],
                data["body"],
                _resolve_contest(data["contests"]),
                transcript=transcript,
            )
    except ValidationError as exc:
        return _back(request, amendment, exc.messages)
    return _back(request, amendment)


def _reformulate(request, target):
    _require_writer(request)
    amendment = (
        target.argument.amendment if isinstance(target, ArgumentRevision) else target.amendment
    )
    form = ReformulationForm(request.POST, user=request.user)
    if not form.is_valid():
        return _back(request, amendment, [m for errs in form.errors.values() for m in errs])
    data = form.cleaned_data
    try:
        with transaction.atomic():
            actor = resolve_actor(request.user, data["acting_as"])
            transcript = resolve_transcript(
                request.user, actor, data["transcript"], data["transcript_content"]
            )
            services.reformulate(actor, target, data["body"], transcript=transcript)
    except ValidationError as exc:
        return _back(request, amendment, exc.messages)
    return _back(request, amendment)


@require_module("debate")
@require_POST
def reformulate_argument(request, pk):
    return _reformulate(request, get_object_or_404(ArgumentRevision, pk=pk))


@require_module("debate")
@require_POST
def reformulate_rationale(request, pk):
    return _reformulate(request, get_object_or_404(AmendmentRevision, pk=pk))


@require_module("debate")
@require_POST
def decide(request, pk):
    _require_writer(request)
    reformulation = get_object_or_404(Reformulation, pk=pk)
    target = reformulation.target
    amendment = (
        target.argument.amendment if isinstance(target, ArgumentRevision) else target.amendment
    )
    form = DecisionForm(request.POST)
    if not form.is_valid():
        return _back(request, amendment, [m for errs in form.errors.values() for m in errs])
    try:
        services.decide_reformulation(
            reformulation, request.user, form.cleaned_data["decision"] == "accept"
        )
    except ValidationError as exc:
        return _back(request, amendment, exc.messages)
    return _back(request, amendment)
