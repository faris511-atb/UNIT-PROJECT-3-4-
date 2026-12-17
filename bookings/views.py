"""The booking steps: 1 showtime -> 2 seats (+ 3D view) -> 3 snacks. Open to everyone.
From step 3 the visitor must log in (@login_required): the seats they chose stay in the session."""

from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.formats import date_format
from django.utils import translation
from main.templatetags import translate_db

from bookings.layouts import (EXPERIENCES, SEAT_TYPE_NAMES, all_labels, capacity, layout_for_js, price_from,
                              seat_map, seat_price, seat_sort_key, seat_type, split_label)
from bookings.models import BookingSeat, Showtime
from food.models import SIZE_NAMES, SIZE_RANK, MenuItem, Offer
from food.pricing import best_offer, food_lines, offer_saving
from movies.views import movies_with_scores

MAX_SEATS = 8
MAX_FOOD_QUANTITY = 10       # of one item and size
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
            return redirect("bookings:snacks")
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


# ---------------------------------------------------------------- step 3: snacks & drinks
@login_required
def snacks(request: HttpRequest) -> HttpResponse:
    cart, showtime = load_cart(request)
    if showtime is None:
        messages.error(request, _("Choose a movie, a showtime and your seats first."))
        return redirect("movies:all")
    food = cart.get("food", {})
    ajax = request.headers.get("X-Requested-With") == "fetch"
    note = ""

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "add":
            item = MenuItem.objects.filter(id=request.POST.get("item") or 0, is_available=True).first()
            size = request.POST.get("size", "") if item and item.has_sizes else ""
            quantity = to_int(request.POST.get("quantity"), 1)
            if item and (not item.has_sizes or size in ("S", "M", "L")) and quantity > 0:
                key = f"{item.id}:{size}"
                food[key] = min(MAX_FOOD_QUANTITY, food.get(key, 0) + quantity)
                note = _("Added %(quantity)s × %(item)s") % {"quantity": quantity, "item": _(item.name)} + (
                    f" ({SIZE_NAMES[size]})" if size else "")
        elif action == "change":
            key = request.POST.get("key", "")
            if key in food:
                quantity = to_int(request.POST.get("quantity"), 0)
                if quantity <= 0:
                    food.pop(key)
                else:
                    food[key] = min(MAX_FOOD_QUANTITY, quantity)
        elif action == "remove":
            food.pop(request.POST.get("key", ""), None)
        elif action == "offer":
            offer = Offer.objects.filter(id=request.POST.get("offer") or 0, is_active=True).first()
            if offer and len(cart["seats"]) < offer.seats:
                note = _("The %(deal)s needs %(seats)s seats. You chose %(chosen)s.") % {
                    "deal": _(offer.name), "seats": offer.seats, "chosen": len(cart["seats"])}
            elif offer:
                add_offer_items(food, offer)
                note = _("%(deal)s added: %(percent)s%% off") % {"deal": _(offer.name), "percent": offer.discount_percent}
        cart["food"] = food
        save_cart(request, cart)
        if action == "continue":
            messages.success(request, _("Your snacks are saved."))
            return redirect("bookings:snacks")
        if ajax:
            context = snacks_context(cart, showtime)
            return JsonResponse({
                "summary": render_to_string("bookings/partials/summary.html", {**context, "editable": True}, request=request),
                "deals": render_to_string("food/partials/deals.html", context, request=request),
                "count": context["summary"]["food_count"], "note": note,
                "in_cart": {item.id: item.in_cart for section in context["sections"] for item in section["items"]},
            })
        if note:
            messages.success(request, note)
        return redirect(reverse("bookings:snacks") + request.POST.get("anchor", ""))

    return render(request, "bookings/snacks.html", snacks_context(cart, showtime))


def to_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def add_offer_items(food: dict, offer) -> None:
    """Add what the deal still needs to the order: the first popcorn and drink of the menu (in the deal's size)
    and the first snack. The visitor can change them after."""
    size = offer.min_size if offer.min_size != "S" else "M"
    lines = food_lines(food)
    have = {
        "popcorn": sum(l["quantity"] for l in lines if l["category"] == "popcorn" and SIZE_RANK[l["size"]] >= SIZE_RANK[offer.min_size]),
        "drinks": sum(l["quantity"] for l in lines if l["category"] == "drinks" and l["size"] and SIZE_RANK[l["size"]] >= SIZE_RANK[offer.min_size]),
        "extras": sum(l["quantity"] for l in lines if l["category"] in ("snacks", "sweets")),
    }
    for category, need in (("popcorn", offer.popcorn), ("drinks", offer.drinks), ("extras", offer.extras)):
        missing = need - have[category]
        if missing <= 0:
            continue
        if category == "extras":
            item = MenuItem.objects.filter(category="snacks", is_available=True).first()
            key = f"{item.id}:" if item else None
        else:
            item = MenuItem.objects.filter(category=category, is_available=True, has_sizes=True).first()
            key = f"{item.id}:{size}" if item else None
        if key:
            food[key] = min(MAX_FOOD_QUANTITY, food.get(key, 0) + missing)


def snacks_context(cart, showtime) -> dict:
    context = step_context(3, showtime, cart["seats"], cart.get("food"))
    summary = context["summary"]
    seat_prices = [seat_price(showtime.hall.experience, label) for label in cart["seats"]]
    offers = []
    for offer in Offer.objects.filter(is_active=True):
        offers.append({"offer": offer, "enough_seats": len(cart["seats"]) >= offer.seats,
                       "applied": summary["offer"] is not None and summary["offer"].id == offer.id,
                       "would_save": offer_saving(offer, seat_prices, summary["food"])})
    sections = []
    for value, label in MenuItem.Category.choices:
        items = [item for item in MenuItem.objects.filter(category=value, is_available=True)]
        if items:
            sections.append({"key": value, "name": label, "items": items})
    in_cart = {}
    for line in summary["food"]:
        in_cart[line["item"].id] = in_cart.get(line["item"].id, 0) + line["quantity"]
    for section in sections:
        for item in section["items"]:
            item.in_cart = in_cart.get(item.id, 0)
    context.update({"sections": sections, "offers": offers, "max_quantity": MAX_FOOD_QUANTITY})
    return context


def owns_booking(request, booking) -> bool:
    by_account = request.user.is_authenticated and booking.user_id == request.user.id
    return by_account or booking.code in request.session.get(MY_BOOKINGS, [])
