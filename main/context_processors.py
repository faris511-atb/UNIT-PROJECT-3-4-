from movies.models import Movie


def menu(request):
    """On every page: the light / dark theme, the categories in the Movies menu."""
    theme = request.COOKIES.get("theme")
    return {"theme": theme if theme in ("light", "dark") else "dark",
            "menu_categories": Movie.Category.choices}
