from declaration.models import Article, ArticleVersion


def make_version(
    key: str,
    number: int,
    position: int,
    title: str,
    body: str,
    is_deleted: bool = False,
) -> ArticleVersion:
    """Create a version (and its Article if needed) for tests."""
    article, _ = Article.objects.get_or_create(key=key)
    return ArticleVersion.objects.create(
        article=article,
        number=number,
        position=position,
        title=title,
        body=body,
        is_deleted=is_deleted,
    )
