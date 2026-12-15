from django.core.paginator import Paginator

PER_PAGE = 6


def paginate(request, items, per_page: int = PER_PAGE, param: str = "page"):
    """The page of items asked for in the URL (?page=2). A wrong or too big page number gives the last page."""
    return Paginator(items, per_page).get_page(request.GET.get(param))
