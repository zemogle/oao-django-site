from django import template

from content.utils import fill_year_tokens

register = template.Library()


@register.filter
def year_tokens(value):
    """Usage: {{ card.html|year_tokens|safe }}"""
    return fill_year_tokens(value)
