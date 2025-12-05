import builtins
from datetime import timedelta

from django import template

register = template.Library()

@register.filter
def split_tags(value):
    if value:
        return [tag.strip() for tag in value.split(',')]
    return []

@register.filter
def div(value, arg):
    """Division filter that handles both numbers and QuerySets"""
    try:
        # Handle case where arg is a QuerySet by getting its length
        if hasattr(arg, 'count'):
            arg = arg.count()
        elif hasattr(arg, '__len__'):
            arg = len(arg)

        return float(value) / float(arg)
    except (ValueError, ZeroDivisionError, TypeError):
        return 0  # Return 0 instead of None for width calculations

@register.filter
def chr(value):
    """Convert integer to corresponding ASCII character"""
    try:
        return builtins.chr(int(value))  # Explicitly use built-in chr
    except (ValueError, TypeError):
        return value

@register.filter
def add_chr(value, arg):
    """Add a number to value and convert to character"""
    try:
        return chr(int(value) + int(arg))
    except (ValueError, TypeError):
        return ''


@register.filter(name='mul')
def mul(value, arg):
    """Multiply the value by the argument."""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return ''

@register.filter
def split(value, arg):
    return value.split(arg)