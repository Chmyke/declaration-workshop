from django.core.paginator import Paginator
from django.shortcuts import render
from journal.models import JournalEntry

from . import services

PAGE_SIZE = 100


def journal(request):
    """The public journal. Stored handles of anonymized accounts are shown as their current
    handle: the entries themselves are never rewritten."""
    page = Paginator(JournalEntry.objects.order_by("seq"), PAGE_SIZE).get_page(
        request.GET.get("page")
    )
    return render(
        request,
        "moderation/journal.html",
        {"page": page, "rows": services.journal_rows(page.object_list)},
    )
