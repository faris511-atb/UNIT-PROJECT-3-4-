"""Small template helpers:  {% load movie_tags %}"""

from django import template

register = template.Library()


@register.filter
def stars(score) -> list[str]:
    """3.6 -> ["full", "full", "full", "half", "empty"]  (used to draw 5 stars)."""
    score = float(score or 0)
    result = []
    for i in range(1, 6):
        if score >= i - 0.25:
            result.append("full")
        elif score >= i - 0.75:
            result.append("half")
        else:
            result.append("empty")
    return result
