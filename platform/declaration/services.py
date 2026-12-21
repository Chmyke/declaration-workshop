"""Reading the versioned declaration text."""

import difflib
import re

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


WORD_TOKEN = re.compile(r"\S+\s*|\s+")


def _split_trailing_space(text: str) -> tuple[str, str]:
    word = text.rstrip()
    return word, text[len(word) :]


def word_diff(a: str, b: str) -> list[tuple[str, str]]:
    """Word-level differences from `a` to `b`, as ("eq" | "del" | "ins", text) segments.

    Tokens are a word with its trailing whitespace; words are matched ignoring that whitespace,
    so appending a word does not mark the previous one as changed. Joining the "eq" and "del"
    segments gives back `a`, joining the "eq" and "ins" segments gives back `b`."""
    old, new = WORD_TOKEN.findall(a), WORD_TOKEN.findall(b)
    matcher = difflib.SequenceMatcher(
        None, [t.rstrip() for t in old], [t.rstrip() for t in new], autojunk=False
    )
    segments: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for old_token, new_token in zip(old[i1:i2], new[j1:j2], strict=True):
                word, old_space = _split_trailing_space(old_token)
                new_space = new_token[len(word) :]
                segments.append(("eq", word))
                if old_space == new_space:
                    segments.append(("eq", old_space))
                else:
                    segments += [("del", old_space), ("ins", new_space)]
            continue
        deleted, inserted = "".join(old[i1:i2]), "".join(new[j1:j2])
        old_word, old_space = _split_trailing_space(deleted)
        new_word, new_space = _split_trailing_space(inserted)
        if old_space == new_space and old_word and new_word:
            segments += [("del", old_word), ("ins", new_word), ("eq", old_space)]
        else:
            segments += [("del", deleted), ("ins", inserted)]
    return _merged(segments)


def _merged(segments: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Drop empty segments and join neighbours of the same kind."""
    merged: list[tuple[str, str]] = []
    for kind, text in segments:
        if not text:
            continue
        if merged and merged[-1][0] == kind:
            merged[-1] = (kind, merged[-1][1] + text)
        else:
            merged.append((kind, text))
    return merged
