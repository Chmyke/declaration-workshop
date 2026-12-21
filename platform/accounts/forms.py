from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Transcript
from .rules import STANCES


class StanceField(forms.TypedChoiceField):
    """The optional declared stance: an empty choice means "not declared" (None)."""

    def __init__(self, **kwargs):
        super().__init__(
            required=False,
            choices=[("", _("Not declared"))] + [(v, label) for v, label in STANCES],
            coerce=int,
            empty_value=None,
            **kwargs,
        )


class AcceptInvitationForm(forms.Form):
    public_handle = forms.SlugField(label=_("Public handle"))
    display_name = forms.CharField(max_length=150, label=_("Display name"))
    password = forms.CharField(widget=forms.PasswordInput, label=_("Password"))
    accept_licence = forms.BooleanField(
        required=False,
        label=_("I accept that my contributions are published under CC BY-SA 4.0"),
    )
    stance = StanceField(
        label=_("Declared stance (optional, public)"),
        help_text=_("You can change or withdraw it at any time from your account."),
    )


class StanceForm(forms.Form):
    stance = StanceField(label=_("Your declared stance"))


class ActingAsForm(forms.Form):
    """Base for write forms: the member writes as themselves or as an AI account they are
    responsible for, attaching a published transcript or uploading a new one.

    The ids are checked by `accounts.services` (403 for an account that is not theirs), so
    the fields only offer choices."""

    acting_as = forms.CharField(required=False, widget=forms.Select, label=_("Acting as"))
    transcript = forms.CharField(required=False, widget=forms.Select, label=_("Transcript"))
    transcript_content = forms.CharField(
        required=False,
        widget=forms.Textarea,
        label=_("New transcript (for an AI account)"),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        accounts = list(user.ai_accounts.all()) if user is not None and user.pk else []
        self.fields["acting_as"].widget.choices = [("", _("Myself"))] + [
            (a.pk, a.public_handle) for a in accounts
        ]
        self.fields["transcript"].widget.choices = [("", "---------")] + [
            (t.pk, f"#{t.pk} ({t.ai_account.public_handle}, {t.created_at:%Y-%m-%d})")
            for t in Transcript.objects.filter(ai_account__in=accounts).select_related("ai_account")
        ]


class TranscriptForm(forms.Form):
    ai_account = forms.CharField(widget=forms.Select, label=_("AI account"))
    content = forms.CharField(widget=forms.Textarea, label=_("Transcript"))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ai_account"].widget.choices = [
            (a.pk, a.public_handle) for a in (user.ai_accounts.all() if user else [])
        ]
