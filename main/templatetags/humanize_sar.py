"""Money in the templates:  {% load humanize_sar %}  {{ 650530|sar }} -> "650,530 SAR",  {{ 15000|sar_short }} -> "15K"."""

from django import template
from django.utils.translation import gettext

register = template.Library()


@register.filter
def sar(value) -> str:
    try:
        number = f"{round(float(value or 0)):,}"
    except (TypeError, ValueError):
        number = "0"
    return gettext("%(price)s SAR") % {"price": number}


@register.filter
def sar_short(value) -> str:
    number = float(value or 0)
    if number >= 1_000_000:
        return f"{number / 1_000_000:g}M"
    if number >= 1000:
        return f"{number / 1000:g}K"
    return f"{number:g}"
