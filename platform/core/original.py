"""Free texts written by contributors (rationales, motivations, reasons) are never
translated: they keep the language they were written in, and say so when the interface is
in another language than the source one."""

from django.utils.translation import get_language
from django.utils.translation import gettext as _
from workshop.languages import SOURCE_LANGUAGE


def shows_original_note() -> bool:
    """True when the interface language is not the source language."""
    language = (get_language() or SOURCE_LANGUAGE).lower()
    return language != SOURCE_LANGUAGE and not language.startswith(SOURCE_LANGUAGE + "-")


def in_original_language(text: str) -> str:
    """`text` followed by the "in the original language" mention when it is needed."""
    if not text or not shows_original_note():
        return text
    return _("%(text)s (in the original language)") % {"text": text}
