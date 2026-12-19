"""The numbers of the admin dashboard: sales, tickets, snacks, movies, experiences and cinemas.

Only confirmed bookings count (a cancelled booking frees its seats, and its BookingSeat rows are deleted).
Ticket money comes from BookingSeat.price (each seat with the price it was sold at), snack money from Booking.food_total.
By default the dashboard shows the REAL online bookings (paid through Moyasar). Box office bookings are sample data
made by `seed_cinemas --sample-sales`; they are shown only when chosen, and only if there are any.
"""

from datetime import timedelta

from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from bookings.layouts import EXPERIENCES
from bookings.models import Booking, BookingSeat, Cinema, EmailDelivery, Hall, Payment, Ticket

SOURCES = {"online": _("Online bookings"), "box_office": _("Box office (sample data)"), "all": _("Online + box office")}
DEFAULT_SOURCE = "online"


def sources() -> dict:
    """The tabs: the box office ones only when sample sales exist."""
    if Booking.objects.filter(is_box_office=True).exists():
        return SOURCES
    return {"online": SOURCES["online"]}


def confirmed_bookings(source: str = "all", cinema=None):
    bookings = Booking.objects.filter(status=Booking.Status.CONFIRMED)
    if cinema is not None:                       # one branch only (the branch dashboard)
        bookings = bookings.filter(showtime__hall__cinema=cinema)
    if source == "online":
        bookings = bookings.filter(is_box_office=False)
    elif source == "box_office":
        bookings = bookings.filter(is_box_office=True)
    return bookings


def sold_seats(source: str = "all", cinema=None):
    return BookingSeat.objects.filter(booking__in=confirmed_bookings(source, cinema))


def totals(source: str = "all", cinema=None) -> dict:
    bookings = confirmed_bookings(source, cinema)
    money = bookings.aggregate(food=Sum("food_total"), discounts=Sum("discount"), revenue=Sum("total"),
                               bookings=Count("id"))
    seats = sold_seats(source, cinema).aggregate(tickets=Count("id"), ticket_revenue=Sum("price"))
    result = {key: value or 0 for key, value in {**money, **seats}.items()}
    result["average"] = round(result["revenue"] / result["bookings"]) if result["bookings"] else 0
    cancelled = Booking.objects.filter(status=Booking.Status.CANCELLED)
    if cinema is not None:
        cancelled = cancelled.filter(showtime__hall__cinema=cinema)
    if source == "online":
        cancelled = cancelled.filter(is_box_office=False)
    result["cancelled"] = cancelled.count()
    return result


def payments_summary() -> dict:
    """Live numbers of the online sales: Moyasar payments, refunds, seat holds, tickets at the door and emails."""
    now = timezone.now()
    paid = Payment.objects.filter(is_booking_payment=True, status__in=Payment.SUCCESS)
    refunded = Payment.objects.filter(status=Payment.Status.REFUNDED)
    paid_sum = paid.aggregate(n=Count("id"), total=Sum("amount"))
    refunded_sum = refunded.aggregate(n=Count("id"), total=Sum("amount"))
    tickets = Ticket.objects.filter(booking__status=Booking.Status.CONFIRMED)
    past = tickets.filter(showtime__starts_at__lt=now)
    past_total, past_used = past.count(), past.filter(status=Ticket.Status.USED).count()
    online = Booking.objects.filter(is_box_office=False)
    finished = online.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.CANCELLED, Booking.Status.UNPAID])
    converted = online.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.CANCELLED]).count()
    return {
        "paid_count": paid_sum["n"] or 0, "paid_total": (paid_sum["total"] or 0) // 100,
        "refunded_count": refunded_sum["n"] or 0, "refunded_total": (refunded_sum["total"] or 0) // 100,
        "failed": Payment.objects.filter(status=Payment.Status.FAILED).count(),
        "attention": Payment.objects.filter(needs_attention=True).count(),
        "holding": online.filter(status=Booking.Status.PENDING, hold_expires_at__gt=now).count(),
        "conversion": round(converted * 100 / finished.count()) if finished.exists() else 0,
        "tickets": tickets.count(), "checked_in": tickets.filter(status=Ticket.Status.USED).count(),
        "upcoming_tickets": tickets.filter(status=Ticket.Status.VALID, showtime__starts_at__gte=now).count(),
        "attendance": round(past_used * 100 / past_total) if past_total else None,
        "emails_sent": EmailDelivery.objects.filter(status=EmailDelivery.Status.SENT).count(),
        "emails_failed": EmailDelivery.objects.filter(status=EmailDelivery.Status.FAILED).count(),
        "not_emailed": online.filter(status=Booking.Status.CONFIRMED, ticket_emailed_at__isnull=True).count(),
    }


def movies_table(source: str = "all", cinema=None) -> list[dict]:
    """Every movie that sold tickets: tickets, ticket money, snack money and the total, the best first."""
    seats = {row["showtime__movie"]: row for row in sold_seats(source, cinema)
             .values("showtime__movie", "showtime__movie__title")
             .annotate(tickets=Count("id"), ticket_revenue=Sum("price"))}
    money = {row["showtime__movie"]: row for row in confirmed_bookings(source, cinema)
             .values("showtime__movie").annotate(bookings=Count("id"), food=Sum("food_total"),
                                                 discounts=Sum("discount"), revenue=Sum("total"))}
    rows = []
    for movie_id, row in seats.items():
        extra = money.get(movie_id, {})
        rows.append({"id": movie_id, "title": row["showtime__movie__title"], "tickets": row["tickets"],
                     "ticket_revenue": row["ticket_revenue"] or 0, "food": extra.get("food") or 0,
                     "bookings": extra.get("bookings") or 0, "revenue": extra.get("revenue") or 0})
    rows.sort(key=lambda r: r["revenue"], reverse=True)
    best = rows[0]["revenue"] if rows else 0
    for row in rows:
        row["share"] = round(row["revenue"] * 100 / best) if best else 0
    return rows


def experiences_table(source: str = "all", cinema=None) -> list[dict]:
    """Standard, IMAX and Suites: tickets, money and how full the halls are. The most booked one is marked."""
    seats = {row["showtime__hall__experience"]: row for row in sold_seats(source, cinema)
             .values("showtime__hall__experience").annotate(tickets=Count("id"), ticket_revenue=Sum("price"),
                                                            bookings=Count("booking", distinct=True))}
    hall_list = Hall.objects.filter(cinema=cinema) if cinema is not None else Hall.objects.all()
    halls = dict(hall_list.values_list("experience").annotate(total=Count("id")))
    rows = []
    for key, info in EXPERIENCES.items():
        row = seats.get(key, {})
        rows.append({"key": key, "name": info["name"], "tagline": info["tagline"], "image": f"main/images/experiences/{key}.jpg",
                     "tickets": row.get("tickets") or 0, "bookings": row.get("bookings") or 0,
                     "revenue": row.get("ticket_revenue") or 0, "halls": halls.get(key, 0)})
    top = max(rows, key=lambda r: r["tickets"]) if rows else None
    all_tickets = sum(r["tickets"] for r in rows)
    for row in rows:
        row["is_top"] = top is not None and row is top and row["tickets"] > 0
        row["share"] = round(row["tickets"] * 100 / all_tickets) if all_tickets else 0
    return rows


def cinemas_table(source: str = "all") -> list[dict]:
    seats = {row["showtime__hall__cinema"]: row for row in sold_seats(source)
             .values("showtime__hall__cinema").annotate(tickets=Count("id"))}
    money = {row["showtime__hall__cinema"]: row for row in confirmed_bookings(source)
             .values("showtime__hall__cinema").annotate(revenue=Sum("total"), food=Sum("food_total"))}
    rows = [{"id": c.id, "name": c.name, "tickets": (seats.get(c.id) or {}).get("tickets", 0),
             "food": (money.get(c.id) or {}).get("food") or 0, "revenue": (money.get(c.id) or {}).get("revenue") or 0}
            for c in Cinema.objects.all()]
    return sorted(rows, key=lambda r: r["revenue"], reverse=True)


def daily_sales(source: str = "all", days_back: int = 6, days_ahead: int = 6, cinema=None) -> list[dict]:
    """Money of each show day (tickets and snacks), from days_back days ago to days_ahead days from today."""
    today = timezone.localdate()
    start, end = today - timedelta(days=days_back), today + timedelta(days=days_ahead)
    tickets = dict(sold_seats(source, cinema).filter(showtime__starts_at__date__range=(start, end))
                   .annotate(day=TruncDate("showtime__starts_at")).values("day").annotate(total=Sum("price"))
                   .values_list("day", "total"))
    food = dict(confirmed_bookings(source, cinema).filter(showtime__starts_at__date__range=(start, end))
                .annotate(day=TruncDate("showtime__starts_at")).values("day")
                .annotate(total=Sum(F("food_total") - F("discount"))).values_list("day", "total"))
    rows = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        t, f = tickets.get(day) or 0, max(food.get(day) or 0, 0)
        rows.append({"day": day, "tickets": t, "food": f, "total": t + f, "is_today": day == today,
                     "is_future": day > today})
    return rows


def chart(rows: list[dict], height: int = 220) -> dict:
    """The bar heights (px) of the sales chart, and 4 round gridlines."""
    biggest = max((r["total"] for r in rows), default=0)
    step = nice_step(biggest / 4) if biggest else 1
    top = step * 4
    for r in rows:
        r["tickets_h"] = round(r["tickets"] * height / top, 1)
        r["food_h"] = round(r["food"] * height / top, 1)
    return {"rows": rows, "height": height, "grid": [{"value": step * i, "y": round(height - step * i * height / top, 1)}
                                                     for i in range(5)]}


def nice_step(raw: float) -> int:
    """12_345 -> 15_000: a round number for the gridlines."""
    import math
    power = 10 ** max(0, int(math.floor(math.log10(raw)))) if raw >= 1 else 1
    for nice in (1, 2, 2.5, 5, 10):
        if raw <= nice * power:
            return int(nice * power)
    return int(10 * power)
