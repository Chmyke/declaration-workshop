"""Interface languages: the single list behind settings, the selector and the translation tool.

Adding a language means adding it here and writing its `locale/<locale>/LC_MESSAGES/django.po`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str  # Django language code, e.g. "zh-hans"
    native_name: str  # how speakers name it, shown in the language selector
    rtl: bool  # written right to left
    reviewed: bool  # interface translation checked by a speaker (else flagged as machine-made)


SOURCE_LANGUAGE = "en"

LANGUAGES: list[Language] = [
    Language("en", "English", rtl=False, reviewed=True),
    Language("fr", "Français", rtl=False, reviewed=False),
    Language("es", "Español", rtl=False, reviewed=False),
    Language("ar", "العربية", rtl=True, reviewed=False),
    Language("zh-hans", "简体中文", rtl=False, reviewed=False),
    Language("ru", "Русский", rtl=False, reviewed=False),
    Language("pt", "Português", rtl=False, reviewed=False),
    Language("de", "Deutsch", rtl=False, reviewed=False),
    Language("hi", "हिन्दी", rtl=False, reviewed=False),
    Language("ja", "日本語", rtl=False, reviewed=False),
    Language("sw", "Kiswahili", rtl=False, reviewed=False),
    Language("eo", "Esperanto", rtl=False, reviewed=False),
]

BY_CODE: dict[str, Language] = {language.code: language for language in LANGUAGES}


def get(code: str | None) -> Language:
    """The language for a Django language code, the source language when unknown."""
    return BY_CODE.get((code or "").lower(), BY_CODE[SOURCE_LANGUAGE])
