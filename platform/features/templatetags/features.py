"""Template tag rendering a block only while a module is switched on."""

from django import template
from django.template.base import Node

from features.services import is_enabled

register = template.Library()


class IfModuleNode(Node):
    def __init__(self, module, nodelist):
        self.module = module
        self.nodelist = nodelist

    def render(self, context):
        if is_enabled(self.module.resolve(context)):
            return self.nodelist.render(context)
        return ""


@register.tag("if_module")
def do_if_module(parser, token):
    """Usage: {% if_module "name" %}...{% endif_module %}"""
    bits = token.split_contents()
    if len(bits) != 2:
        raise template.TemplateSyntaxError("'if_module' takes exactly one module name.")
    module = parser.compile_filter(bits[1])
    nodelist = parser.parse(("endif_module",))
    parser.delete_first_token()
    return IfModuleNode(module, nodelist)
