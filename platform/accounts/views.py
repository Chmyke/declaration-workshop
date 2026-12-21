from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from .forms import AcceptInvitationForm, StanceForm, TranscriptForm
from .models import Invitation, Transcript
from .services import accept_invitation, add_transcript, can_write, resolve_actor, set_stance


def _add_errors(form, error: ValidationError) -> None:
    if hasattr(error, "error_dict"):
        for field, errors in error.message_dict.items():
            form.add_error(field if field in form.fields else None, errors)
    else:
        form.add_error(None, error.messages)


def accept(request, token):
    invitation = get_object_or_404(Invitation, token=token)
    usable = invitation.accepted_at is None and not invitation.is_expired
    form = AcceptInvitationForm(request.POST or None)
    if usable and request.method == "POST" and form.is_valid():
        try:
            user = accept_invitation(token, **form.cleaned_data)
        except ValidationError as error:
            _add_errors(form, error)
        else:
            login(request, user)
            return redirect("home")
    return render(request, "accounts/accept.html", {"form": form, "usable": usable})


def transcript_detail(request, pk):
    transcript = get_object_or_404(
        Transcript.objects.select_related("ai_account", "uploaded_by"), pk=pk
    )
    return render(request, "accounts/transcript_detail.html", {"transcript": transcript})


def transcript_new(request):
    """The responsible human publishes a transcript for one of their AI accounts."""
    if not can_write(request.user):
        raise PermissionDenied
    form = TranscriptForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            ai_account = resolve_actor(request.user, data["ai_account"])
            transcript = add_transcript(request.user, ai_account, data["content"])
        except ValidationError as error:
            _add_errors(form, error)
        else:
            return redirect("transcript_detail", pk=transcript.pk)
    return render(request, "accounts/transcript_new.html", {"form": form})


@login_required
def profile(request):
    """The member's own page: declare, change or withdraw the optional public stance."""
    form = StanceForm(request.POST or None, initial={"stance": request.user.stance})
    if request.method == "POST" and form.is_valid():
        try:
            set_stance(request.user, form.cleaned_data["stance"])
        except ValidationError as error:
            _add_errors(form, error)
        else:
            return redirect("profile")
    return render(request, "accounts/profile.html", {"form": form})
