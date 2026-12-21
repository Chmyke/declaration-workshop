from accounts.middleware import previous_visit
from django.shortcuts import get_object_or_404, render
from features.services import require_module
from moderation.services import changes_since

from . import services
from .models import Article
from .why import explain_version

SINCE_LIMIT = 10


@require_module("declaration")
def text(request):
    """The declaration in force; for a returning member, what changed since their last visit
    first, and the articles changed since then marked new."""
    context = {"versions": services.current_text()}
    previous = previous_visit(request)
    if previous is not None:
        context["since"] = changes_since(previous, SINCE_LIMIT)
    return render(request, "declaration/text.html", context)


@require_module("declaration")
def article(request, key):
    article = get_object_or_404(Article, key=key)
    versions = list(article.versions.order_by("number"))
    # (version, previous version, why): every version says why it exists.
    history = [
        (version, previous, explain_version(version))
        for version, previous in zip(versions, [None, *versions], strict=False)
    ]
    return render(
        request,
        "declaration/article.html",
        {
            "article": article,
            "current": services.current_version(article),
            "history": history,
        },
    )


@require_module("declaration")
def diff(request, key, a, b):
    article = get_object_or_404(Article, key=key)
    version_a = get_object_or_404(article.versions, number=a)
    version_b = get_object_or_404(article.versions, number=b)
    title_diff = services.word_diff(version_a.title, version_b.title)
    body_diff = services.word_diff(version_a.body, version_b.body)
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
            # The why of the newer version, when the two are consecutive.
            "why": explain_version(version_b) if b == a + 1 else None,
        },
    )
