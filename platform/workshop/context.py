"""Template context shared by every page."""

from django.utils.translation import get_language

from workshop import languages


def language(request):
    """The interface languages and the current one (direction, review state)."""
    current = languages.get(get_language())
    return {
        "site_languages": languages.LANGUAGES,
        "current_site_language": current,
        "current_language_reviewed": current.reviewed,
    }
