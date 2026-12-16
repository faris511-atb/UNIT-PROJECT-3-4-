"""{% load translate_db %}  {{ item.name|tr }}: a text saved in the database (menu items, deals, cinemas, halls) in the
visitor's language, when main/content_i18n.py lists it. Anything else is shown as it was typed."""

import re

from django import template
from django.utils.translation import gettext

register = template.Library()
HALL = re.compile(r"^Hall (\d+)$")


@register.filter
def tr(value) -> str:
    if value in (None, ""):
        return ""
    text = str(value)
    match = HALL.match(text)
    if match:
        return gettext("Hall %(number)s") % {"number": match.group(1)}
    return gettext(text)
