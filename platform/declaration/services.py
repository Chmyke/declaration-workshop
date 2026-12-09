"""Reading the versioned declaration text."""

import difflib

from .models import Article, ArticleVersion


def current_version(article: Article) -> ArticleVersion:
    """The highest-numbered version of `article`."""
    return article.versions.order_by("-number").first()


def current_text() -> list[ArticleVersion]:
    """Current, non-deleted version of every article, sorted by position."""
    latest = {}
    for version in ArticleVersion.objects.select_related("article").order_by("number"):
        latest[version.article_id] = version
    return sorted(
        (v for v in latest.values() if not v.is_deleted),
        key=lambda v: (v.position, v.article.key),
    )


def diff_versions(a: ArticleVersion, b: ArticleVersion) -> list[str]:
    """Unified diff lines between two versions (title and body)."""
    old = [f"# {a.title}", *a.body.splitlines()]
    new = [f"# {b.title}", *b.body.splitlines()]
    return list(difflib.unified_diff(old, new, f"v{a.number}", f"v{b.number}", lineterm=""))
