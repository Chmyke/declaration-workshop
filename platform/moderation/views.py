from accounts.middleware import previous_visit
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.utils import timezone
from journal.models import JournalEntry, JournalHead
from journal.services import HEAD_PK, verify_chain

from . import services

PAGE_SIZE = 100
CHANGES_PAGE_SIZE = 50
# The public chain check rehashes the whole journal: its result is kept this long, per head.
VERIFY_CACHE_SECONDS = 60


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


def changes(request):
    """What changed: the journal read in plain words, most recent first. Lines recorded after
    the reader's previous visit are marked new."""
    page = Paginator(JournalEntry.objects.order_by("-seq"), CHANGES_PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    return render(
        request,
        "moderation/changes.html",
        {
            "page": page,
            "lines": services.change_lines(page.object_list, previous_visit(request)),
        },
    )


def _chain_check() -> dict:
    """The chain check, recomputed when the journal head moved or after
    VERIFY_CACHE_SECONDS (tampering with past entries does not move the head)."""
    last_seq, last_hash = JournalHead.objects.filter(pk=HEAD_PK).values_list(
        "last_seq", "last_hash"
    ).first() or (0, "")
    key = f"journal-verify:{last_seq}:{last_hash}"
    result = cache.get(key)
    if result is None:
        result = {
            "invalid": verify_chain(),
            "count": JournalEntry.objects.count(),
            "checked_at": timezone.now(),
        }
        cache.set(key, result, VERIFY_CACHE_SECONDS)
    return result


def journal_verify(request):
    """Recompute every fingerprint of the journal and say whether the chain holds."""
    return render(request, "moderation/journal_verify.html", _chain_check())


@login_required
def anonymize_account(request):
    """Self-service anonymization: explicit confirmation, then the member is signed out."""
    if request.method == "POST":
        services.anonymize(request.user, requested_by=request.user)
        logout(request)
        return redirect("home")
    return render(request, "moderation/anonymize.html")
