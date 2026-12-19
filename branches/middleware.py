"""A branch account sees only its branch's pages (like the door staff only see the scanner).

Any other page (the home page, movies, booking steps, My bookings, profile, the snacks menu...) sends it back to its
branch dashboard, and the navigation shows only the branch's pages. The views still check that the branch is its own
(branches/access.py). An account that is also staff or superuser uses the whole site as usual.
"""

from django.conf import settings
from django.shortcuts import redirect
from django.urls import Resolver404, resolve

from branches.access import branch_of

ALLOWED_PAGES = {
    "branches:home", "branches:dashboard", "branches:hall_add", "branches:hall_edit", "branches:hall_delete",
    "branches:showtimes", "branches:showtime_delete",
    "bookings:ticket",                          # the e-ticket of a booking of the branch (checked in the view)
    "accounts:login", "accounts:logout", "set_language", "javascript-catalog",
}
# only for a branch account that was also given the ticket scanner (bookings.check_in_ticket)
SCANNER_PAGES = {"bookings:ticket_scanner", "bookings:ticket_scan", "bookings:check_ticket_entry",
                 "bookings:check_ticket"}


def is_branch_only(user) -> bool:
    if not user.is_authenticated or user.is_staff or user.is_superuser:
        return False
    return branch_of(user) is not None


class BranchOnlyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.branch_only = is_branch_only(request.user)
        if request.branch_only and not self.allowed(request):
            return redirect("branches:home")
        return self.get_response(request)

    @staticmethod
    def allowed(request) -> bool:
        path = request.path_info
        if path.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            return True
        try:
            name = resolve(path).view_name
        except Resolver404:
            return True                         # the 404 page
        if name in SCANNER_PAGES:
            return request.user.has_perm("bookings.check_in_ticket")
        return name in ALLOWED_PAGES
