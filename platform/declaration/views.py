from django.shortcuts import get_object_or_404, render
from features.services import require_module

from . import services
from .models import Article


@require_module("declaration")
def text(request):
    return render(request, "declaration/text.html", {"versions": services.current_text()})


@require_module("declaration")
def article(request, key):
    article = get_object_or_404(Article, key=key)
    versions = list(article.versions.order_by("number"))
    history = list(zip(versions, [None, *versions], strict=False))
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
        },
    )
