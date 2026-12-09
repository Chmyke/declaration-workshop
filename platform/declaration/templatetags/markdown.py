from django import template
from django.utils.safestring import mark_safe

from declaration.rendering import render_markdown

register = template.Library()


@register.filter(name="markdown")
def markdown_filter(text):
    # Safe: render_markdown output is sanitised by nh3.
    return mark_safe(render_markdown(text or ""))  # noqa: S308
