from django.contrib.auth import login
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from .forms import AcceptInvitationForm
from .models import Invitation
from .services import accept_invitation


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
