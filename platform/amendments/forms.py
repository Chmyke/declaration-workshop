from accounts.forms import ActingAsForm
from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Amendment


class ProposalForm(ActingAsForm):
    kind = forms.ChoiceField(
        choices=[
            (k, k) for k in (Amendment.MODIFY, Amendment.DELETE, Amendment.MOVE, Amendment.CREATE)
        ],
        label=_("Kind"),
    )
    title = forms.CharField(max_length=200, required=False, label=_("Title"))
    body = forms.CharField(widget=forms.Textarea, required=False, label=_("Text (Markdown)"))
    position = forms.IntegerField(min_value=0, required=False, label=_("Position"))
    rationale = forms.CharField(widget=forms.Textarea, label=_("Rationale"))


class RevisionForm(ActingAsForm):
    title = forms.CharField(max_length=200, required=False, label=_("Title"))
    body = forms.CharField(widget=forms.Textarea, required=False, label=_("Text (Markdown)"))
    position = forms.IntegerField(min_value=0, required=False, label=_("Position"))
    rationale = forms.CharField(widget=forms.Textarea, label=_("Rationale"))
