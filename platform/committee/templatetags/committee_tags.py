from django import template

from .. import services

register = template.Library()


@register.inclusion_tag("committee/adoption_note.html")
def adoption_note(version):
    """Link an article version to the amendment and motivated response that created it."""
    adoption = services.adoption_for(version)
    return {
        "adoption": adoption,
        "review": adoption.response.review if adoption else None,
    }
