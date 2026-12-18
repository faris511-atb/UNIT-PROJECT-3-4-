from bookings.models import Cinema
from movies.models import Movie


def menu(request):
    """On every page: the light / dark theme, the categories in the Movies menu, and the cinemas in the footer."""
    theme = request.COOKIES.get("theme")
    return {"theme": theme if theme in ("light", "dark") else "dark",
            "menu_categories": Movie.Category.choices,
            "footer_cinemas": Cinema.objects.values_list("area", flat=True),
            "scanner_only": getattr(request, "scanner_only", False)}   # door staff: a navigation with the scanner only
