"""The share card (Open Graph / Twitter): links must be full (https://site/...), not /static/... or /media/..."""

from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def absolute_url(context, value):
    """A path, a full URL or an image field -> a full URL on this site (R2 images are already full URLs)."""
    if hasattr(value, "url"):                  # an ImageField: empty -> nothing, otherwise its address
        value = value.url if value else ""
    if not value:
        return ""
    request = context.get("request")
    return request.build_absolute_uri(value) if request else value
