from django import template

from .. import services

register = template.Library()


@register.simple_tag
def masked_notice(obj) -> str:
    """ "Masked content: <reason>" when the committee masked `obj`, else an empty string."""
    return services.masked_notice(obj)
