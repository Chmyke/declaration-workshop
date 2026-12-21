"""Why an amendment is no longer open: one plain, translated sentence per settled state.

A masked amendment says why it was masked (the public masking notice) whatever its state;
otherwise rejected, withdrawn and to-update amendments each say what happened. Open, under
review and adopted amendments need no sentence (an adoption's why is on the article).

`words` shortens the contributors' free text (for lists) before the original-language mention
is added, so the mention is never cut off."""

from committee.models import MotivatedResponse
from core.original import in_original_language
from declaration.services import current_version
from django.utils.text import Truncator
from django.utils.translation import gettext as _
from moderation.services import masked_notice

from .models import Amendment


def _free_text(text: str, words: int | None) -> str:
    """A contributor's free text, shortened to `words` if given, then marked as original."""
    if words is not None:
        text = Truncator(text).words(words)
    return in_original_language(text)


def _rejection(amendment: Amendment, words: int | None) -> str:
    response = (
        MotivatedResponse.objects.filter(
            review__amendment=amendment, decision=MotivatedResponse.REJECTED
        )
        .order_by("-created_at", "-id")
        .first()
    )
    if response is None:
        return _("The committee rejected this amendment.")
    return _("The committee rejected this amendment. Its motivation: %(motivation)s") % {
        "motivation": _free_text(response.motivation, words)
    }


def _outdated(amendment: Amendment) -> str:
    current = current_version(amendment.target_version.article)
    return _(
        "The article changed after this amendment was written (version %(number)s is now in "
        "force): its author must update it to the current text before the debate goes on."
    ) % {"number": current.number}


def explain_state(amendment: Amendment, words: int | None = None) -> str | None:
    """The sentence saying why `amendment` is masked, rejected, withdrawn or to update."""
    notice = masked_notice(amendment)
    if notice:
        return _free_text(notice, words)
    if amendment.state == Amendment.REJECTED:
        return _rejection(amendment, words)
    if amendment.state == Amendment.WITHDRAWN:
        return _("Its author withdrew this amendment: it will be neither debated nor decided.")
    if amendment.state == Amendment.NEEDS_UPDATE:
        return _outdated(amendment)
    return None
