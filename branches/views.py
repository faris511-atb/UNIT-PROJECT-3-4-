"""The branch pages.

- Branch dashboard  /branch/  (the branch's own accounts) or /branch/<id>/ (the superuser, any branch):
  the branch's sales (tickets, snacks, deals), a sales chart by show day, the movies, the halls and every booking.
"""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext_lazy

from bookings import stats
from bookings.models import Booking, Showtime, Ticket
from branches.access import branch_of, get_branch_or_403
from main.pagination import paginate

WHEN = {"": gettext_lazy("Any time"), "upcoming": gettext_lazy("Upcoming shows"), "today": gettext_lazy("Today"),
        "past": gettext_lazy("Past shows")}


@login_required
def home(request: HttpRequest) -> HttpResponse:
    """/branch/: the branch account's own dashboard; the superuser goes to the dashboard (its Cinemas table opens
    any branch)."""
    branch = branch_of(request.user)
    if branch is not None:
        return dashboard_page(request, branch)
    if request.user.is_superuser:
        return redirect("bookings:reports")
    raise PermissionDenied


@login_required
def dashboard(request: HttpRequest, cinema_id: int) -> HttpResponse:
    return dashboard_page(request, get_branch_or_403(request, cinema_id))


def halls_table(cinema, source) -> list:
    """The branch's halls with their capacity, upcoming showtimes and tickets sold."""
    now = timezone.now()
    sold = dict(stats.sold_seats(source, cinema).values_list("showtime__hall").annotate(n=Count("id")))
    halls = list(cinema.halls.annotate(
        upcoming=Count("showtimes", filter=Q(showtimes__starts_at__gt=now)),
        showtime_count=Count("showtimes")).order_by("name"))
    for hall in halls:
        hall.tickets = sold.get(hall.id, 0)
    return halls


def branch_bookings(request, cinema):
    """The branch's online bookings, filtered by status, show time and a search (code, name, mobile, email)."""
    bookings = (Booking.objects.filter(showtime__hall__cinema=cinema, is_box_office=False)
                .select_related("showtime__movie", "showtime__hall", "user"))
    filters = {"status": request.GET.get("status", ""), "when": request.GET.get("when", ""),
               "q": request.GET.get("q", "").strip()}
    if filters["status"] in Booking.Status.values:
        bookings = bookings.filter(status=filters["status"])
    else:
        filters["status"] = ""
    now, today = timezone.now(), timezone.localdate()
    if filters["when"] == "upcoming":
        bookings = bookings.filter(showtime__starts_at__gt=now)
    elif filters["when"] == "today":
        bookings = bookings.filter(showtime__starts_at__date=today)
    elif filters["when"] == "past":
        bookings = bookings.filter(showtime__starts_at__lte=now)
    else:
        filters["when"] = ""
    if filters["q"]:
        q = filters["q"]
        bookings = bookings.filter(Q(code__icontains=q) | Q(full_name__icontains=q) | Q(phone__icontains=q)
                                   | Q(email__icontains=q) | Q(showtime__movie__title__icontains=q))
    return bookings, filters


def today_numbers(cinema) -> dict:
    today, now = timezone.localdate(), timezone.now()
    shows = Showtime.objects.filter(hall__cinema=cinema, starts_at__date=today)
    tickets = Ticket.objects.filter(showtime__in=shows, booking__status=Booking.Status.CONFIRMED)
    return {"shows": shows.count(), "shows_left": shows.filter(starts_at__gt=now).count(),
            "tickets": tickets.count(), "checked_in": tickets.filter(status=Ticket.Status.USED).count(),
            "holding": Booking.objects.filter(showtime__hall__cinema=cinema, status=Booking.Status.PENDING,
                                              hold_expires_at__gt=now).count()}


def dashboard_page(request, cinema) -> HttpResponse:
    source = "online"          # the real bookings, paid through Moyasar
    bookings, filters = branch_bookings(request, cinema)
    sales = stats.daily_sales(source, cinema=cinema)
    experiences = [x for x in stats.experiences_table(source, cinema) if x["halls"] or x["tickets"]]
    context = {
        "cinema": cinema, "totals": stats.totals(source, cinema), "today": today_numbers(cinema),
        "sales": stats.chart(sales), "sales_total": sum(r["total"] for r in sales),
        "movies": stats.movies_table(source, cinema), "experiences": experiences,
        "halls": halls_table(cinema, source),
        "page_obj": paginate(request, bookings), "filters": filters, "statuses": Booking.Status.choices,
        "whens": WHEN, "accounts": cinema.staff.select_related("user"),
        "is_own_branch": branch_of(request.user) == cinema,
    }
    return render(request, "branches/dashboard.html", context)
