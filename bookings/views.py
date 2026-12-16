"""The booking steps: 1 showtime -> 2 seats (+ 3D view). Open to everyone."""

from datetime import date, timedelta

from django.contrib import messages
from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.formats import date_format
from django.utils import translation
from main.templatetags import translate_db

from bookings.layouts import (EXPERIENCES, SEAT_TYPE_NAMES, all_labels, capacity, layout_for_js, price_from,
                              seat_map, seat_price, seat_sort_key, seat_type, split_label)
from bookings.models import BookingSeat, Showtime
from food.pricing import best_offer, food_lines
from movies.views import movies_with_scores

MAX_SEATS = 8
DAYS_AHEAD = 7
CART = "booking"            # the booking in progress (in the session)


# ---------------------------------------------------------------- helpers
def sold_seats(showtime, exclude_booking=None) -> set[str]:
    """Seats that are already sold."""
    seats = BookingSeat.objects.filter(showtime=showtime)
    if exclude_booking is not None:
        seats = seats.exclude(booking=exclude_booking)
    return set(seats.values_list("seat", flat=True))


def ticket_lines(showtime, seats) -> list[dict]:
    """[{"name": "Premium", "seats": ["F7", "F8"], "price": 49, "count": 2, "total": 98}, ...]"""
    experience = showtime.hall.experience
    lines = {}
    for label in sorted(seats, key=seat_sort_key):
        row, _number = split_label(label)
        kind = seat_type(experience, row)
        line = lines.setdefault(kind, {"name": SEAT_TYPE_NAMES[kind], "seats": [], "price": seat_price(experience, label), "count": 0, "total": 0})
        line["seats"].append(label)
        line["count"] += 1
        line["total"] += line["price"]
    return list(lines.values())


def price_summary(showtime, seats, food=None) -> dict:
    """Tickets + food & drinks - the best deal = total (SAR, VAT included)."""
    tickets = ticket_lines(showtime, seats)
    foods = food_lines(food or {})
    seat_prices = [seat_price(showtime.hall.experience, label) for label in seats]
    offer, discount = best_offer(seat_prices, foods)
    tickets_total = sum(line["total"] for line in tickets)
    food_total = sum(line["total"] for line in foods)
    total = tickets_total + food_total - discount
    return {"lines": tickets, "food": foods, "count": len(seats), "food_count": sum(l["quantity"] for l in foods),
            "tickets_total": tickets_total, "food_total": food_total, "offer": offer, "discount": discount,
            "total": total, "vat": round(total * 15 / 115, 2)}


def get_cart(request) -> dict:
    return request.session.get(CART, {})


def save_cart(request, cart: dict) -> None:
    request.session[CART] = cart
    request.session.modified = True


def load_cart(request):
    """The booking in progress and its showtime, or (cart, None) when there is nothing to continue."""
    cart = get_cart(request)
    if not cart.get("seats"):
        return cart, None
    showtime = Showtime.objects.select_related("movie", "hall__cinema").filter(id=cart.get("showtime_id")).first()
    if showtime is None or showtime.is_past:
        return cart, None
    return cart, showtime


def step_context(step: int, showtime, seats, food=None) -> dict:
    return {"step": step, "showtime": showtime, "movie": showtime.movie, "hall": showtime.hall,
            "cinema": showtime.hall.cinema, "summary": price_summary(showtime, seats, food)}


# ---------------------------------------------------------------- step 1: choose a day, a cinema, an experience and a time
def showtimes(request: HttpRequest, movie_id: int) -> HttpResponse:
    movie = get_object_or_404(movies_with_scores(), id=movie_id)
    today = timezone.localdate()
    upcoming = list(
        Showtime.objects.filter(movie=movie, starts_at__gt=timezone.now(),
                                starts_at__date__lt=today + timedelta(days=DAYS_AHEAD))
        .select_related("hall__cinema").annotate(sold=Count("booked_seats")).order_by("starts_at")
    )
    for show in upcoming:
        show.local_day = timezone.localtime(show.starts_at).date()

    # The day tabs at the top
    days = []
    for offset in range(DAYS_AHEAD):
        day = today + timedelta(days=offset)
        count = sum(1 for show in upcoming if show.local_day == day)
        name = _("Today") if offset == 0 else _("Tomorrow") if offset == 1 else date_format(day, "D")
        days.append({"date": day, "value": day.isoformat(), "name": name, "count": count})

    try:
        selected_day = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        selected_day = next((d["date"] for d in days if d["count"]), today)
    experience = request.GET.get("experience", "")
    if experience not in EXPERIENCES:
        experience = ""

    # Group the day's showtimes: cinema -> experience -> times
    cinemas = {}
    for show in upcoming:
        if show.local_day != selected_day or (experience and show.hall.experience != experience):
            continue
        cinema = cinemas.setdefault(show.hall.cinema_id, {"cinema": show.hall.cinema, "experiences": {}})
        exp = cinema["experiences"].setdefault(show.hall.experience, {
            "key": show.hall.experience, "name": EXPERIENCES[show.hall.experience]["name"],
            "price_from": price_from(show.hall.experience), "halls": set(), "times": []})
        exp["halls"].add(show.hall.name)
        left = capacity(show.hall.experience) - show.sold
        exp["times"].append({"show": show, "left": left, "low": left <= capacity(show.hall.experience) * 0.2})

    order = list(EXPERIENCES)
    groups = []
    for data in cinemas.values():
        exps = sorted(data["experiences"].values(), key=lambda e: order.index(e["key"]))
        for e in exps:
            e["halls"] = "، ".join(translate_db.tr(h) for h in sorted(e["halls"])) if translation.get_language_bidi() \
                else ", ".join(sorted(e["halls"]))
        groups.append({"cinema": data["cinema"], "experiences": exps})
    groups.sort(key=lambda g: g["cinema"].name)

    return render(request, "bookings/showtimes.html", {
        "movie": movie, "days": days, "selected_day": selected_day, "experience": experience,
        "experiences": [(key, value["name"]) for key, value in EXPERIENCES.items()],
        "groups": groups, "step": 1,
    })


# ---------------------------------------------------------------- step 2: choose the seats (and see the view in 3D)
def select_seats(request: HttpRequest, showtime_id: int) -> HttpResponse:
    showtime = get_object_or_404(Showtime.objects.select_related("movie", "hall__cinema"), id=showtime_id)
    if showtime.is_past:
        messages.error(request, _("This showtime has already started. Please choose another time."))
        return redirect("bookings:showtimes", movie_id=showtime.movie_id)

    experience = showtime.hall.experience
    cart = get_cart(request)
    sold = sold_seats(showtime)
    same = cart.get("showtime_id") == showtime.id
    selected = [s for s in cart.get("seats", []) if s not in sold] if same else []
    error = ""

    if request.method == "POST":
        # The seats come as checkboxes (seat=E7&seat=E8), or as one text "E7,E8"
        raw = request.POST.getlist("seat") or request.POST.get("seats", "").split(",")
        chosen = [label.strip().upper() for label in raw if label.strip()]
        chosen = list(dict.fromkeys(chosen))
        taken = set(chosen) & sold
        if not chosen:
            error = _("Choose at least one seat.")
        elif len(chosen) > MAX_SEATS:
            error = _("You can book up to %(max)s seats at a time.") % {"max": MAX_SEATS}
        elif not set(chosen) <= all_labels(experience):
            error = _("One of the chosen seats does not exist.")
        elif taken:
            error = _("Sorry, %(seats)s was just booked. Please choose another seat.") % {
                "seats": ", ".join(sorted(taken, key=seat_sort_key))}
        else:
            new_cart = {"showtime_id": showtime.id, "seats": sorted(chosen, key=seat_sort_key)}
            if same:
                for key in ("customer", "food"):
                    if cart.get(key):
                        new_cart[key] = cart[key]
            save_cart(request, new_cart)
            messages.success(request, _("Your seats are saved: %(seats)s.") % {"seats": ", ".join(new_cart["seats"])})
            return redirect("bookings:seats", showtime_id=showtime.id)
        selected = [s for s in chosen if s not in sold]

    movie = showtime.movie
    context = step_context(2, showtime, selected)          # the seats page shows the tickets only
    context.update({
        "rows": seat_map(experience, sold),
        "selected": sorted(selected, key=seat_sort_key),
        "max_seats": MAX_SEATS,
        "error": error,
        "experience_info": EXPERIENCES[experience],
        "seats_left": capacity(experience) - len(sold),
        # Everything the seat map and the 3D hall need (sent with json_script)
        "hall_data": {
            "layout": layout_for_js(experience, sold),
            "selected": sorted(selected, key=seat_sort_key),
            "maxSeats": MAX_SEATS,
            "hall": {"name": showtime.hall.name, "cinema": showtime.hall.cinema.name, "experience": experience,
                     "experienceName": EXPERIENCES[experience]["name"]},
            "movie": {"title": movie.title, "poster": movie.featured_image.url, "youtubeId": movie.youtube_id,
                      "trailerFile": movie.trailer_file.url if movie.trailer_file else "",
                      "gallery": [picture.image.url for picture in movie.gallery.all()[:10]]},
        },
    })
    return render(request, "bookings/seats.html", context)


def owns_booking(request, booking) -> bool:
    by_account = request.user.is_authenticated and booking.user_id == request.user.id
    return by_account or booking.code in request.session.get(MY_BOOKINGS, [])
