from bookings.models import Cinema
from branches.access import branch_of
from movies.models import Movie


def menu(request):
    """On every page: the light / dark theme, the categories in the Movies menu, and the cinemas in the footer."""
    theme = request.COOKIES.get("theme")
    return {"theme": theme if theme in ("light", "dark") else "dark",
            "menu_categories": Movie.Category.choices,
            "footer_cinemas": Cinema.objects.values_list("area", flat=True),
            "scanner_only": getattr(request, "scanner_only", False),   # door staff: a navigation with the scanner only
            "branch_only": getattr(request, "branch_only", False),   # a branch account: its branch's pages only
            "my_branch": branch_of(request.user) if hasattr(request, "user") else None}   # a branch account's branch   # door staff: a navigation with the scanner only
