from movies.models import Movie


def menu(request):
    """On every page: the categories in the Movies menu."""
    return {"menu_categories": Movie.Category.choices}
