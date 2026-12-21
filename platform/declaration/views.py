from accounts.middleware import previous_visit
from django.shortcuts import get_object_or_404, render
from django.utils.translation import get_language
from features.services import require_module
from moderation.services import changes_since

from . import services
from .models import Article
from .translations import readings
from .why import explain_version

SINCE_LIMIT = 10
# Query parameter asking for the authoritative English text instead of a translation.
OFFICIAL_TEXT = "text"


def _reading_context(request, versions) -> dict:
    """How `versions` read in the interface language, and the translation notice to show:
    "translated" over an unofficial translation, "official" over the English text the reader
    asked for instead of one, none otherwise."""
    translated = readings(versions, get_language())
    shown = [reading for reading in translated if reading.translation]
    official = bool(shown) and request.GET.get(OFFICIAL_TEXT) == "en"
    if official:
        return {"readings": readings(versions, "en"), "translation_notice": "official"}
    return {
        "readings": translated,
        "translation_notice": "translated" if shown else None,
        "translation_reviewed": all(reading.translation.reviewed for reading in shown),
        "official_text_url": f"?{OFFICIAL_TEXT}=en",
    }


@require_module("declaration")
def text(request):
    """The declaration in force; for a returning member, what changed since their last visit
    first, and the articles changed since then marked new."""
    context = _reading_context(request, services.current_text())
    previous = previous_visit(request)
    if previous is not None:
        context["since"] = changes_since(previous, SINCE_LIMIT)
    return render(request, "declaration/text.html", context)


@require_module("declaration")
def article(request, key):
    article = get_object_or_404(Article, key=key)
    versions = list(article.versions.order_by("number"))
    current = services.current_version(article)
    # (version, previous version, why): every version says why it exists.
    history = [
        (version, previous, explain_version(version))
        for version, previous in zip(versions, [None, *versions], strict=False)
    ]
    context = _reading_context(request, [current] if current else [])
    context["reading"] = next(iter(context.pop("readings")), None)
    context.update(article=article, current=current, history=history)
    return render(request, "declaration/article.html", context)


@require_module("declaration")
def diff(request, key, a, b):
    article = get_object_or_404(Article, key=key)
    version_a = get_object_or_404(article.versions, number=a)
    version_b = get_object_or_404(article.versions, number=b)
    title_diff = services.word_diff(version_a.title, version_b.title)
    body_diff = services.word_diff(version_a.body, version_b.body)
    previous = previous_visit(request)
    return render(
        request,
        "declaration/diff.html",
        {
            "article": article,
            "a": version_a,
            "b": version_b,
            "title_diff": title_diff,
            "body_diff": body_diff,
            "unchanged": all(kind == "eq" for kind, _ in title_diff + body_diff),
            # The newer version replaced the older one since the member's previous visit.
            "replaced_since_visit": previous is not None and version_b.created_at > previous,
            # The why of the newer version, when the two are consecutive.
            "why": explain_version(version_b) if b == a + 1 else None,
        },
    )
