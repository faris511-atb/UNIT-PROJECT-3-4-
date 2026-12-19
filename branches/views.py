"""The branch pages.

- Branch dashboard  /branch/  (the branch's own accounts) or /branch/<id>/ (the superuser, any branch):
  the branch's sales (tickets, snacks, deals), a sales chart by show day, the movies, the halls and every booking.
- Halls: add, edit (name; the experience only while the hall has no showtimes), delete (only with no bookings).
- Branches  /branch/manage/  (superuser): every branch with its accounts; add a branch; make a login for a branch.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_lazy, ngettext
from django.views.decorators.http import require_POST

from bookings import stats
from bookings.models import Booking, BookingSeat, Cinema, Hall, Showtime, Ticket
from branches.access import branch_of, get_branch_or_403, require_superuser
from branches.forms import BranchAccountForm, BranchScheduleForm, CinemaForm, HallForm
from branches.models import BranchStaff
from main.pagination import paginate

WHEN = {"": gettext_lazy("Any time"), "upcoming": gettext_lazy("Upcoming shows"), "today": gettext_lazy("Today"),
        "past": gettext_lazy("Past shows")}


@login_required
def home(request: HttpRequest) -> HttpResponse:
    """/branch/: the branch account's own dashboard; the superuser goes to the list of branches."""
    branch = branch_of(request.user)
    if branch is not None:
        return dashboard_page(request, branch)
    if request.user.is_superuser:
        return redirect("branches:manage")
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
        "halls": halls_table(cinema, source), "hall_form": HallForm(cinema=cinema),
        "page_obj": paginate(request, bookings), "filters": filters, "statuses": Booking.Status.choices,
        "whens": WHEN, "accounts": cinema.staff.select_related("user"),
        "is_own_branch": branch_of(request.user) == cinema,
    }
    return render(request, "branches/dashboard.html", context)


# ---------------------------------------------------------------- halls
@login_required
def hall_add(request: HttpRequest, cinema_id: int) -> HttpResponse:
    cinema = get_branch_or_403(request, cinema_id)
    form = HallForm(request.POST or None, cinema=cinema)
    if request.method == "POST" and form.is_valid():
        hall = form.save()
        messages.success(request, _("%(hall)s was added to %(branch)s. Add its showtimes so customers can book it.")
                         % {"hall": hall.name, "branch": cinema.name})
        return redirect(reverse("branches:showtimes", args=[cinema.id]) + f"?hall={hall.id}#add")
    return render(request, "branches/hall_form.html", {"cinema": cinema, "form": form})


@login_required
def hall_edit(request: HttpRequest, cinema_id: int, hall_id: int) -> HttpResponse:
    cinema = get_branch_or_403(request, cinema_id)
    hall = get_object_or_404(Hall, id=hall_id, cinema=cinema)
    form = HallForm(request.POST or None, instance=hall, cinema=cinema)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("The hall was saved."))
        return redirect(back_to(request, cinema) + "#halls")
    return render(request, "branches/hall_form.html", {"cinema": cinema, "form": form, "hall": hall})


def hall_has_bookings(hall) -> bool:
    return Booking.objects.filter(showtime__hall=hall).exists() or BookingSeat.objects.filter(showtime__hall=hall).exists()


@login_required
def hall_delete(request: HttpRequest, cinema_id: int, hall_id: int) -> HttpResponse:
    """GET: the confirmation page. POST: delete the hall (and its empty showtimes). A hall with bookings is kept:
    deleting it would delete the bookings, the tickets and the sales history too."""
    cinema = get_branch_or_403(request, cinema_id)
    hall = get_object_or_404(Hall, id=hall_id, cinema=cinema)
    if hall_has_bookings(hall):
        messages.error(request, _("This hall has bookings, so it can't be deleted."))
        return redirect(back_to(request, cinema) + "#halls")
    if request.method == "POST":
        name = hall.name
        hall.delete()
        messages.success(request, _("%(hall)s was deleted.") % {"hall": name})
        return redirect(back_to(request, cinema) + "#halls")
    return render(request, "branches/hall_delete.html", {"cinema": cinema, "hall": hall,
                                                        "showtimes": hall.showtimes.count()})


def back_to(request, cinema) -> str:
    if branch_of(request.user) == cinema:
        return reverse("branches:home")
    return reverse("branches:dashboard", args=[cinema.id])


# ---------------------------------------------------------------- showtimes: what makes a hall bookable
@login_required
def showtimes(request: HttpRequest, cinema_id: int) -> HttpResponse:
    """The branch's coming showtimes by day, and a form to add more (movie, hall, first day, times, days).
    Customers book the showtimes of the next 7 days."""
    from bookings.layouts import capacity
    from bookings.schedule import ScheduleForm
    cinema = get_branch_or_403(request, cinema_id)
    initial = {}
    if request.GET.get("hall", "").isdigit():
        initial["hall"] = request.GET["hall"]
    form = BranchScheduleForm(request.POST or None, initial=initial, cinema=cinema)
    if request.method == "POST" and form.is_valid():
        added = form.save()
        messages.success(request, ngettext("%(count)s showtime added.", "%(count)s showtimes added.", len(added))
                         % {"count": len(added)})
        return redirect(reverse("branches:showtimes", args=[cinema.id]) + "#list")
    shows = list(Showtime.objects.filter(hall__cinema=cinema, starts_at__gt=timezone.now())
                 .select_related("movie", "hall").annotate(sold=Count("booked_seats")).order_by("starts_at"))
    days = {}
    for show in shows:
        show.seats = capacity(show.hall.experience)
        days.setdefault(timezone.localtime(show.starts_at).date(), []).append(show)
    return render(request, "branches/showtimes.html", {
        "cinema": cinema, "form": form, "days": days, "count": len(shows), "hall_gap": ScheduleForm.gap_text(),
        "has_halls": cinema.halls.exists(), "back": back_to(request, cinema)})


@login_required
@require_POST
def showtime_delete(request: HttpRequest, cinema_id: int, showtime_id: int) -> HttpResponse:
    cinema = get_branch_or_403(request, cinema_id)
    show = get_object_or_404(Showtime, id=showtime_id, hall__cinema=cinema)
    if show.is_past:
        messages.error(request, _("This showtime has already started."))
    elif show.booked_seats.exists() or show.bookings.exists():
        messages.error(request, _("Seats are sold for this showtime, so it can't be deleted."))
    else:
        show.delete()
        messages.success(request, _("The showtime was deleted."))
    return redirect(reverse("branches:showtimes", args=[cinema.id]) + "#list")


# ---------------------------------------------------------------- the superuser: every branch and its accounts
@login_required
def manage(request: HttpRequest) -> HttpResponse:
    require_superuser(request)
    form = CinemaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cinema = form.save()
        messages.success(request, _("The branch %(branch)s was added. Add its halls and a login for it.")
                         % {"branch": cinema.name})
        return redirect("branches:dashboard", cinema_id=cinema.id)
    money = {row["showtime__hall__cinema"]: row for row in stats.confirmed_bookings("online")
             .values("showtime__hall__cinema").annotate(revenue=Sum("total"), bookings=Count("id"))}
    branches = list(Cinema.objects.annotate(hall_count=Count("halls", distinct=True))
                    .prefetch_related("staff__user"))
    for cinema in branches:
        row = money.get(cinema.id) or {}
        cinema.revenue, cinema.booking_count = row.get("revenue") or 0, row.get("bookings") or 0
    return render(request, "branches/manage.html", {"branches": branches, "form": form})


@login_required
def account_add(request: HttpRequest, cinema_id: int) -> HttpResponse:
    require_superuser(request)
    cinema = get_object_or_404(Cinema, id=cinema_id)
    form = BranchAccountForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(cinema)
        messages.success(request, _("The account %(username)s can now log in and manage %(branch)s.")
                         % {"username": user.username, "branch": cinema.name})
        return redirect("branches:manage")
    return render(request, "branches/account_form.html", {"cinema": cinema, "form": form})


@login_required
@require_POST
def account_remove(request: HttpRequest, cinema_id: int, user_id: int) -> HttpResponse:
    """Take the branch away from an account (the account itself stays, as a normal customer account)."""
    require_superuser(request)
    link = get_object_or_404(BranchStaff.objects.select_related("user", "cinema"), cinema_id=cinema_id, user_id=user_id)
    link.delete()
    messages.success(request, _("%(username)s no longer manages %(branch)s.")
                     % {"username": link.user.username, "branch": link.cinema.name})
    return redirect("branches:manage")
