"""Readable, translated labels for amendment states and kinds."""

from django import template
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from ..models import Amendment
from ..why import explain_state

register = template.Library()

STATE_LABELS = {
    Amendment.OPEN: _("Open for debate"),
    Amendment.UNDER_REVIEW: _("Under committee review"),
    Amendment.ADOPTED: _("Adopted"),
    Amendment.REJECTED: _("Rejected"),
    Amendment.WITHDRAWN: _("Withdrawn"),
    Amendment.NEEDS_UPDATE: _("Needs an update"),
}

# Badge modifier by state: settled outcomes in their tone, the rest neutral.
STATE_TONES = {
    Amendment.ADOPTED: "badge--ok",
    Amendment.REJECTED: "badge--contested",
    Amendment.NEEDS_UPDATE: "badge--contested",
}

KIND_LABELS = {
    Amendment.FOUNDING: _("Founding text"),
    Amendment.MODIFY: _("Change of an article"),
    Amendment.CREATE: _("New article"),
    Amendment.DELETE: _("Removal of an article"),
    Amendment.MOVE: _("Move of an article"),
}


@register.filter
def state_label(state: str) -> str:
    return STATE_LABELS.get(state, state)


@register.filter
def kind_label(kind: str) -> str:
    return KIND_LABELS.get(kind, kind)


@register.simple_tag
def state_badge(state: str) -> str:
    """The state as a badge, toned for adopted, rejected and to-update amendments."""
    tone = STATE_TONES.get(state)
    css = f"badge {tone}" if tone else "badge"
    return format_html('<span class="{}" data-state="{}">{}</span>', css, state, state_label(state))


@register.simple_tag
def state_why(amendment, words=None) -> str | None:
    """Why a listed amendment is masked, rejected, withdrawn or to update (see `why`); `words`
    shortens the free text only, never the original-language mention."""
    return explain_state(amendment, words)
