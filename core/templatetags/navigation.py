from django import template

from core.navigation import build_navigation

register = template.Library()


@register.simple_tag(takes_context=True)
def get_navigation(context):
    return build_navigation(context['request'])
