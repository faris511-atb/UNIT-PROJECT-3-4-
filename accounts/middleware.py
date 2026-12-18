"""Door staff (Ticket checkers with no other permission) only use the ticket scanner.

Any other page (home, movies, profile, the admin...) sends them to the scanner, so a phone at the hall entrance
shows the scanner and nothing else. Static and media files and logging out still work.
"""

from django.conf import settings
from django.shortcuts import redirect
from django.urls import Resolver404, resolve

from accounts.roles import is_scanner_only

ALLOWED_PAGES = {
    "bookings:ticket_scanner", "bookings:ticket_scan", "bookings:check_ticket_entry", "bookings:check_ticket",
    "accounts:login", "accounts:logout", "set_language", "javascript-catalog",
}


class ScannerOnlyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.scanner_only = is_scanner_only(request.user)
        if request.scanner_only and not self.allowed(request.path_info):
            return redirect("bookings:ticket_scanner")
        return self.get_response(request)

    @staticmethod
    def allowed(path: str) -> bool:
        if path.startswith((settings.STATIC_URL, settings.MEDIA_URL)):
            return True
        try:
            return resolve(path).view_name in ALLOWED_PAGES
        except Resolver404:
            return False
