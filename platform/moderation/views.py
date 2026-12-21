from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from journal.models import JournalEntry
from journal.services import verify_chain

from . import services

PAGE_SIZE = 100


def _page_of(seq: str | None) -> int | None:
    """The journal page holding entry `seq` (from `?at=`), or None when it is not a number."""
    if seq is None or not seq.isdigit():
        return None
    return JournalEntry.objects.filter(seq__lt=int(seq)).count() // PAGE_SIZE + 1


def journal(request):
    """The public journal, each entry read in plain words above its raw record. Stored handles
    of anonymized accounts are shown as their current handle: the entries themselves are never
    rewritten. `?at=<seq>` opens the page holding that entry."""
    number = _page_of(request.GET.get("at")) or request.GET.get("page")
    page = Paginator(JournalEntry.objects.order_by("seq"), PAGE_SIZE).get_page(number)
    return render(
        request,
        "moderation/journal.html",
        {"page": page, "rows": services.journal_rows(page.object_list)},
    )


def journal_verify(request):
    """Recompute every fingerprint of the journal and say whether the chain holds."""
    return render(
        request,
        "moderation/journal_verify.html",
        {"invalid": verify_chain(), "count": JournalEntry.objects.count()},
    )


@login_required
def anonymize_account(request):
    """Self-service anonymization: explicit confirmation, then the member is signed out."""
    if request.method == "POST":
        services.anonymize(request.user, requested_by=request.user)
        logout(request)
        return redirect("home")
    return render(request, "moderation/anonymize.html")
