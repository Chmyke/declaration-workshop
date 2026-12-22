"""Template context shared by every page."""

from accounts import middleware
from core.original import shows_original_note
from django.utils.translation import get_language

from workshop import languages


def language(request):
    """The interface languages and the current one (direction, review state)."""
    current = languages.get(get_language())
    return {
        "site_languages": languages.LANGUAGES,
        "current_site_language": current,
        "current_language_reviewed": current.reviewed,
        # Contributors' free texts are shown untranslated: say so in another language.
        "original_language_note": shows_original_note(),
    }


def previous_visit(request):
    """The signed-in member's previous visit (datetime), or None: nothing then reads as new;
    and whether this page opens the visit (only then do new items play their arrival)."""
    return {
        "previous_visit": middleware.previous_visit(request),
        "first_page_of_visit": middleware.first_page_of_visit(request),
    }
