from core.immutable import ImmutableModel
from django.conf import settings
from django.db import models


class Article(models.Model):
    """A stable identity for one article; its text lives in versions."""

    key = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.key


class ArticleVersion(ImmutableModel):
    """One immutable revision of an article. The link to the originating amendment
    is carried by `Adoption` (committee app), not here."""

    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    position = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    body = models.TextField(help_text="Markdown, English.")
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(ImmutableModel.Meta):
        ordering = ["article", "number"]
        constraints = [
            models.UniqueConstraint(fields=["article", "number"], name="unique_article_number"),
        ]

    def __str__(self):
        return f"{self.article.key} v{self.number}"


class ArticleTranslation(ImmutableModel):
    """An unofficial translation of one article version; only the English text is
    authoritative. Produced outside the platform and imported, never edited: a corrected
    translation is a new row (a speaker's review is stored with `reviewed`)."""

    version = models.ForeignKey(
        ArticleVersion, on_delete=models.PROTECT, related_name="translations"
    )
    language = models.CharField(max_length=10, choices=settings.LANGUAGES)
    title = models.CharField(max_length=200)
    body = models.TextField(help_text="Markdown, in `language`.")
    reviewed = models.BooleanField(default=False, help_text="Checked by a speaker.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(ImmutableModel.Meta):
        ordering = ["version", "language"]
        constraints = [
            models.UniqueConstraint(
                fields=["version", "language", "reviewed"], name="unique_translation"
            ),
        ]

    def __str__(self):
        return f"{self.version} [{self.language}]"
