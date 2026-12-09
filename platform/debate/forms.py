from accounts.forms import ActingAsForm
from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Argument


class ArgumentForm(ActingAsForm):
    side = forms.ChoiceField(choices=[(s, s) for s in Argument.SIDES], label=_("Side"))
    body = forms.CharField(widget=forms.Textarea, label=_("Argument"))
    # "arg:<ArgumentRevision id>" or "rat:<AmendmentRevision id>"; empty for no contest.
    contests = forms.CharField(required=False, label=_("Contests"))


class ReformulationForm(ActingAsForm):
    body = forms.CharField(widget=forms.Textarea, label=_("Your reformulation"))


class DecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[("accept", "accept"), ("refuse", "refuse")])
