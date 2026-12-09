from django import forms
from django.utils.translation import gettext_lazy as _


class AcceptInvitationForm(forms.Form):
    public_handle = forms.SlugField(label=_("Public handle"))
    display_name = forms.CharField(max_length=150, label=_("Display name"))
    password = forms.CharField(widget=forms.PasswordInput, label=_("Password"))
    accept_licence = forms.BooleanField(
        required=False,
        label=_("I accept that my contributions are published under CC BY-SA 4.0"),
    )
