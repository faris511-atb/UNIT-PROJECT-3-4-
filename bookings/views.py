"""The booking steps: 1 showtime -> 2 seats (+ 3D view) -> 3 snacks -> 4 your details -> 5 payment -> 6 e-ticket.
And My Bookings, and the Reports page (bookings.view_booking).

Steps 1 and 2 are open to everyone (with the 3D view). From step 3 the visitor must log in (@login_required):
the seats they chose stay in the session while they log in or sign up.

Payment (Moyasar): "Continue to payment" on step 4 HOLDS the seats (a PENDING booking, bookings/checkout.py). Step 5
shows Moyasar's payment form. When Moyasar sends the customer back (payment_return) or calls the webhook, the server
fetches the payment from Moyasar's API and only then confirms the booking, makes the tickets and emails them."""

import json
import logging
import secrets
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required, permission_required
from django.db import DatabaseError, IntegrityError
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _, ngettext
from django.utils.formats import date_format
from django.utils import translation
from main.templatetags import translate_db

from bookings.forms import CustomerForm, FindBookingForm, TicketCheckForm
from bookings.layouts import (EXPERIENCES, SEAT_TYPE_NAMES, all_labels, capacity, layout_for_js, price_from,
                              seat_map, seat_price, seat_sort_key, seat_type, split_label)
from bookings.models import Booking, BookingSeat, Showtime, Ticket, WebhookEvent
from accounts.models import get_profile
from bookings import checkout, moyasar, stats, tickets as ticket_codes
from bookings.checkout import CheckoutExpired, SeatTaken
from bookings.emails import send_cancellation_email, send_ticket_email, ticket_recipient
from bookings.qr import qr_image
from main import ai
from main.pagination import paginate
from food.models import SIZE_NAMES, SIZE_RANK, MenuItem, Offer
from food.pricing import best_offer, food_lines, offer_saving
from movies.views import movies_with_scores

MAX_SEATS = 8
MAX_FOOD_QUANTITY = 10       # of one item and size
DAYS_AHEAD = 7
CART = "booking"            # the booking in progress (in the session)
MY_BOOKINGS = "my_bookings"  # the codes of this visitor's bookings (in the session)
HOLD = "pending"            # in the cart: the code of the PENDING booking that holds the seats while paying

logger = logging.getLogger("bookings.payments")


# ---------------------------------------------------------------- helpers
def sold_seats(showtime, exclude_booking=None) -> set[str]:
    """Seats that are sold or held by another customer's checkout (expired holds are freed first)."""
    checkout.release_expired_holds(showtime)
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


def cart_hold(request, cart):
    """The PENDING / UNPAID booking that this cart's checkout made (None if there is none)."""
    code = cart.get(HOLD)
    if not code or not request.user.is_authenticated:
        return None
    return Booking.objects.select_related("showtime__movie", "showtime__hall__cinema").filter(
        code=code, user=request.user, is_box_office=False).first()


def drop_hold(request, cart, reason: str) -> None:
    """The cart changed (other seats, other snacks): the old hold no longer matches, so free its seats."""
    booking = cart_hold(request, cart)
    if booking is not None and booking.status == Booking.Status.PENDING:
        checkout.abandon(booking, reason)
    if cart.pop(HOLD, None):
        save_cart(request, cart)


def remember_booking(request, code: str) -> None:
    codes = request.session.get(MY_BOOKINGS, [])
    if code not in codes:
        codes.insert(0, code)
    request.session[MY_BOOKINGS] = codes[:50]


def new_code() -> str:
    """A short code that is hard to guess, e.g. "CC7F3A91C2"."""
    while True:
        code = "CC" + secrets.token_hex(4).upper()
        if not Booking.objects.filter(code=code).exists():
            return code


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
    own_hold = cart_hold(request, cart)
    sold = sold_seats(showtime, exclude_booking=own_hold)     # the customer's own held seats are not "taken"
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
            drop_hold(request, cart, "seats changed")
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


# ---------------------------------------------------------------- step 4: your details
@login_required
def details(request: HttpRequest) -> HttpResponse:
    cart, showtime = load_cart(request)
    if showtime is None:
        messages.error(request, _("Choose a movie, a showtime and your seats first."))
        return redirect("movies:all")

    # The form is filled from the account and its profile the first time
    user = request.user
    initial = cart.get("customer") or {"full_name": user.get_full_name(), "email": user.email,
                                       "phone": get_profile(user).phone}
    form = CustomerForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        cart["customer"] = form.cleaned_data
        save_cart(request, cart)
        try:
            hold_for_cart(request, cart, showtime)
        except SeatTaken as error:
            messages.error(request, _("Sorry, %(seats)s was just booked by someone else. Please choose again.") % {"seats": error})
            cart["seats"] = []
            save_cart(request, cart)
            return redirect("bookings:seats", showtime_id=showtime.id)
        return redirect("bookings:payment")

    context = step_context(4, showtime, cart["seats"], cart.get("food"))
    context["form"] = form
    return render(request, "bookings/details.html", context)


# ---------------------------------------------------------------- step 5: payment (Moyasar)
def hold_for_cart(request, cart, showtime) -> Booking:
    """Hold the cart's seats in a PENDING booking (or keep the hold already made for exactly this cart)."""
    seats = cart["seats"]
    summary = price_summary(showtime, seats, cart.get("food"))
    customer = cart["customer"]
    booking = cart_hold(request, cart)
    same_cart = (booking is not None and booking.status == Booking.Status.PENDING and booking.showtime_id == showtime.id
                 and booking.seat_labels == seats and booking.total == summary["total"])
    if same_cart:
        Booking.objects.filter(pk=booking.pk).update(full_name=customer["full_name"], phone=customer["phone"],
                                                     email=customer["email"])
        return booking
    drop_hold(request, cart, "checkout started again")
    booking = checkout.hold_seats(showtime=showtime, seats=seats, summary=summary, customer=customer,
                                  user=request.user, code=new_code(), language=translation.get_language())
    cart[HOLD] = booking.code
    save_cart(request, cart)
    return booking


def payment_urls(booking, request=None) -> dict:
    """callback: where Moyasar sends the customer back. The address the customer is using right now (this PC, the
    phone through the tunnel...), so it still works after SITE_URL's tunnel changed. Only hosts in ALLOWED_HOSTS
    reach this code."""
    path = reverse("bookings:payment_return", args=[booking.code])
    if request is None:
        return_url = settings.SITE_URL.rstrip("/") + path
    else:
        # a tunnel talks to runserver over http, but the customer's browser uses https (X-Forwarded-Proto)
        https = request.is_secure() or request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip() == "https"
        return_url = ("https" if https else "http") + "://" + request.get_host() + path
    callback = return_url
    return {"callback": callback,
            "prepare": reverse("bookings:payment_prepare", args=[booking.code]),
            "save": reverse("bookings:payment_save", args=[booking.code])}


@login_required
@never_cache
def payment(request: HttpRequest) -> HttpResponse:
    cart, showtime = load_cart(request)
    booking = cart_hold(request, cart) if cart else None
    if booking is not None and booking.status == Booking.Status.CONFIRMED:
        return redirect("bookings:ticket", code=booking.code)          # already paid (e.g. the Back button)
    if showtime is None:
        messages.error(request, _("Choose a movie, a showtime and your seats first."))
        return redirect("movies:all")
    if not cart.get("customer"):
        return redirect("bookings:details")
    if booking is None or booking.status not in (Booking.Status.PENDING, Booking.Status.UNPAID):
        try:
            booking = hold_for_cart(request, cart, showtime)
        except SeatTaken as error:
            return seats_lost(request, cart, showtime, str(error))
    elif not booking.hold_is_active:
        try:
            booking = checkout.renew_hold(booking)
        except SeatTaken as error:
            return seats_lost(request, cart, showtime, str(error))
        except CheckoutExpired:
            drop_hold(request, cart, "checkout too old")
            messages.error(request, _("Your checkout expired. Please check your seats and continue again."))
            return redirect("bookings:seats", showtime_id=showtime.id)

    context = step_context(5, showtime, booking.seat_labels, cart.get("food"))
    attempts = list(booking.payments.order_by("-created_at")[:3])
    context.update({
        "customer": cart["customer"], "booking": booking, "attempts": attempts,
        "payments_ready": moyasar.is_configured(), "test_mode": not moyasar.is_live(),
        "moyasar_version": settings.MOYASAR_FORM_VERSION,
        "hold_minutes": settings.BOOKING_HOLD_MINUTES,
        # Everything payment.js needs. Public values only: the secret key never leaves the server.
        "moyasar_data": {"config": moyasar.form_config(booking, payment_urls(booking, request)["callback"]),
                         "prepareUrl": payment_urls(booking)["prepare"], "saveUrl": payment_urls(booking)["save"],
                         "holdExpiresAt": booking.hold_expires_at.isoformat() if booking.hold_expires_at else None},
    })
    return render(request, "bookings/payment.html", context)


def seats_lost(request, cart, showtime, taken: str) -> HttpResponse:
    drop_hold(request, cart, "seat taken")
    messages.error(request, _("Sorry, %(seats)s was booked by someone else while you were away. Please choose again.")
                   % {"seats": taken})
    cart["seats"] = []
    save_cart(request, cart)
    return redirect("bookings:seats", showtime_id=showtime.id)


def own_pending_booking(request, code) -> Booking:
    booking = get_object_or_404(Booking.objects.select_related("showtime"), code=code, is_box_office=False)
    if booking.user_id != request.user.id:
        raise PermissionDenied
    return booking


@login_required
@require_POST
def payment_prepare(request: HttpRequest, code: str) -> JsonResponse:
    """Moyasar's on_initiating: called by payment.js right before the card is sent to Moyasar.
    Refuses (409) when the booking is already paid, so the same booking can't be paid twice, or when a seat
    was lost; otherwise renews the seat hold so it covers 3-D Secure."""
    booking = own_pending_booking(request, code)
    if booking.status == Booking.Status.CONFIRMED:
        return JsonResponse({"ok": False, "error": _("This booking is already paid."),
                             "redirect": reverse("bookings:ticket", args=[booking.code])}, status=409)
    if booking.status == Booking.Status.CANCELLED or not moyasar.is_configured():
        return JsonResponse({"ok": False, "error": _("This booking can't be paid.")}, status=409)
    try:
        booking = checkout.renew_hold(booking)
    except (SeatTaken, CheckoutExpired):
        return JsonResponse({"ok": False, "error": _("Your seat hold ended and a seat was taken. Please choose again."),
                             "redirect": reverse("bookings:seats", args=[booking.showtime_id])}, status=409)
    return JsonResponse({"ok": True, "holdExpiresAt": booking.hold_expires_at.isoformat()})


@login_required
@require_POST
def payment_save(request: HttpRequest, code: str) -> JsonResponse:
    """Moyasar's on_completed: the payment was created (before 3-D Secure). Keep its id, so the payment can still be
    checked if the customer's connection drops during 3-D Secure (python manage.py reconcile_payments)."""
    booking = own_pending_booking(request, code)
    try:
        payment_id = str(json.loads(request.body or b"{}").get("id", ""))
    except (ValueError, AttributeError):
        payment_id = ""
    if not moyasar.valid_payment_id(payment_id):
        return JsonResponse({"ok": False}, status=400)
    try:
        data = moyasar.fetch_payment(payment_id)          # check it really is this booking's payment
    except moyasar.MoyasarError as error:
        logger.warning("Could not save payment %s for %s yet: %s", payment_id, booking.code, error)
        return JsonResponse({"ok": True}, status=201)    # the callback / webhook will still check it
    if str((data.get("metadata") or {}).get("booking_code")) == booking.code:
        outcome = checkout.apply_payment(data, booking=booking, source="form")
        if outcome.newly_confirmed:                     # e.g. a wallet payment that is already paid at this point
            send_ticket_email(outcome.booking)
    return JsonResponse({"ok": True}, status=201)


@never_cache
@require_GET
def payment_return(request: HttpRequest, code: str) -> HttpResponse:
    """Moyasar's callback_url: the customer is sent back here with ?id=...&status=...&message=...
    The status in the address is NOT trusted: the payment is fetched from Moyasar with the secret key."""
    booking = get_object_or_404(Booking.objects.select_related("showtime"), code=code, is_box_office=False)
    payment_id = request.GET.get("id", "")
    if not moyasar.valid_payment_id(payment_id):
        messages.warning(request, _("The payment was cancelled. Your seats are still held for a few minutes."))
        return redirect("bookings:payment")
    try:
        outcome = checkout.fetch_and_apply(payment_id, booking=booking, source="callback")
    except (moyasar.MoyasarError, DatabaseError) as error:
        logger.error("Callback for %s could not check payment %s: %s", booking.code, payment_id, error)
        # Nothing was confirmed. The page reloads itself and tries again (the webhook may also confirm it).
        return render(request, "bookings/payment_processing.html", {"booking": booking}, status=202)
    return payment_outcome_response(request, outcome, booking)


def payment_outcome_response(request, outcome, booking) -> HttpResponse:
    cart = get_cart(request)
    result = outcome.result
    if result in ("confirmed", "already_paid", "duplicate_refunded"):
        booking = outcome.booking
        is_owner = request.user.is_authenticated and booking.user_id == request.user.id
        if cart.get(HOLD) == booking.code:
            request.session.pop(CART, None)
        if is_owner:                                    # someone else opening this address gets no access to it
            remember_booking(request, booking.code)
            profile = get_profile(request.user)
            if not profile.phone:                       # keep the mobile number for the next booking
                profile.phone = booking.phone
                profile.save(update_fields=["phone"])
        if outcome.newly_confirmed:
            messages.success(request, _("Payment received. Your booking %(code)s is confirmed.") % {"code": booking.code})
            send_confirmation(request, booking)
        elif result == "duplicate_refunded":
            messages.info(request, outcome.message)
        return redirect("bookings:ticket", code=booking.code)
    if result == "seats_lost":
        request.session.pop(CART, None)
        messages.error(request, outcome.message)
        return redirect("bookings:seats", showtime_id=booking.showtime_id)
    if result == "failed":
        messages.error(request, _("Payment declined: %(reason)s No money was taken. You can try again.")
                       % {"reason": outcome.message})
    elif result == "pending":
        messages.warning(request, _("The payment was not completed. No money was taken. You can try again."))
    else:
        messages.error(request, outcome.message or _("The payment could not be confirmed."))
    return redirect("bookings:payment")


def send_confirmation(request, booking) -> None:
    """Email the tickets. A failed email never undoes the booking: it is logged and can be sent again."""
    if send_ticket_email(booking):
        messages.info(request, _("Your tickets were emailed to %(email)s.") % {"email": ticket_recipient(booking)})
    else:
        messages.warning(request, _("We couldn't email your tickets right now. They are saved here and in My Bookings, "
                                    "and you can send them again from this page."))


@login_required
@require_POST
def payment_cancel(request: HttpRequest, code: str) -> HttpResponse:
    """The customer gives up paying: free the seats now (instead of waiting for the hold to end)."""
    booking = own_pending_booking(request, code)
    cart = get_cart(request)
    if booking.status == Booking.Status.PENDING:
        checkout.abandon(booking, "cancelled by the customer")
    if cart.get(HOLD) == booking.code:
        cart.pop(HOLD)
        save_cart(request, cart)
    messages.info(request, _("Payment cancelled. No money was taken and your seats were released."))
    return redirect("bookings:seats", showtime_id=booking.showtime_id)


@csrf_exempt
@require_POST
def moyasar_webhook(request: HttpRequest) -> HttpResponse:
    """Moyasar calls this for payment events (set it up in the Moyasar dashboard with the same secret token as
    MOYASAR_WEBHOOK_SECRET). The secret is checked, every event is handled once (WebhookEvent.event_id), and the
    payment is fetched again from the API before anything is changed."""
    secret = settings.MOYASAR_WEBHOOK_SECRET
    if not secret:
        return HttpResponse("Webhooks are not configured", status=503)
    try:
        event = json.loads(request.body)
    except ValueError:
        return HttpResponse("Bad JSON", status=400)
    if not isinstance(event, dict) or not constant_time_compare(str(event.get("secret_token", "")), secret):
        logger.warning("Webhook refused: wrong secret token (from %s)", request.META.get("REMOTE_ADDR"))
        return HttpResponse("Forbidden", status=403)
    event_id, event_type = str(event.get("id", "")), str(event.get("type", ""))
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    payment_id = str(data.get("id", ""))
    if not event_id:
        return HttpResponse("No event id", status=400)
    if WebhookEvent.objects.filter(event_id=event_id).exists():
        return HttpResponse("Already handled")
    if not event_type.startswith("payment_") or not moyasar.valid_payment_id(payment_id):
        WebhookEvent.objects.create(event_id=event_id, type=event_type[:40], payment_id=payment_id[:64],
                                    live=bool(event.get("live")), result="ignored")
        return HttpResponse("Ignored")
    try:
        outcome = checkout.fetch_and_apply(payment_id, source=f"webhook:{event_type}")
    except (moyasar.MoyasarError, DatabaseError) as error:
        logger.error("Webhook %s: payment %s could not be checked: %s", event_id, payment_id, error)
        return HttpResponse("Try again later", status=503)            # Moyasar sends it again later
    try:
        WebhookEvent.objects.create(event_id=event_id, type=event_type[:40], payment_id=payment_id,
                                    live=bool(event.get("live")), result=outcome.result)
    except IntegrityError:
        pass                                                           # the same event arrived twice at once
    if outcome.newly_confirmed:
        send_ticket_email(outcome.booking)
    return HttpResponse("OK")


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
        if action != "continue":
            drop_hold(request, cart, "snacks changed")          # the total changes, so the old hold is not valid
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
            return redirect("bookings:details")
        if ajax:
            context = snacks_context(cart, showtime)
            return JsonResponse({
                "summary": render_to_string("bookings/partials/summary.html", {**context, "editable": True}, request=request),
                "deals": render_to_string("food/partials/deals.html", context, request=request),
                "count": context["summary"]["food_count"], "note": note,
                "in_cart": {item.id: item.in_cart for section in context["sections"] for item in section["items"]},
                "lines": counter_lines(context["summary"]),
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
    context.update({"sections": sections, "offers": offers, "max_quantity": MAX_FOOD_QUANTITY,
                    "counter": counter_data(sections, offers, summary)})
    return context


def counter_lines(summary) -> list[dict]:
    """The food in the order, for the 3D counter's tray: one entry per item and size."""
    return [{"key": line["key"], "item": line["item"].id, "size": line["size"], "quantity": line["quantity"],
             "category": line["category"]} for line in summary["food"]]


def counter_data(sections, offers, summary) -> dict:
    """The real menu (names, photos, sizes and prices from the database) for the 3D counter of the snacks step."""
    tr = translate_db.tr
    categories = []
    for section in sections:
        items = []
        for item in section["items"]:
            items.append({
                "id": item.id, "code": item.name.lower(), "name": tr(item.name), "description": tr(item.description),
                "image": item.image.url if item.image else "", "badge": tr(item.badge), "price": item.price,
                "sizes": [{"code": code, "name": str(name), "price": price} for code, name, price in item.size_options()],
            })
        categories.append({"key": section["key"], "name": str(section["name"]), "items": items})
    deals = [{"id": o["offer"].id, "name": tr(o["offer"].name), "percent": o["offer"].discount_percent,
              "includes": o["offer"].includes(), "seats": o["offer"].seats, "enough_seats": o["enough_seats"],
              "applied": o["applied"]} for o in offers]
    return {"categories": categories, "deals": deals, "lines": counter_lines(summary)}


# ---------------------------------------------------------------- step 6: the e-ticket
def booking_summary(booking, seats) -> dict:
    """The summary of a saved booking (the prices it was paid with)."""
    foods = [{"item": None, "name": i.name, "size_name": i.size, "quantity": i.quantity, "unit": i.unit_price, "total": i.line_total}
             for i in booking.items.all()]
    return {"lines": ticket_lines(booking.showtime, seats), "food": foods, "count": len(seats),
            "food_count": sum(f["quantity"] for f in foods), "tickets_total": booking.tickets_total or booking.total,
            "food_total": booking.food_total, "offer": None, "offer_name": booking.offer_name, "discount": booking.discount,
            "total": booking.total}


def can_see_booking(request, booking) -> bool:
    """The owner (account or this device), the team (bookings.view_booking) when they scan the QR code, or the
    accounts of the branch where the show is."""
    from branches.access import can_manage_branch
    return (owns_booking(request, booking) or request.user.has_perm("bookings.view_booking")
            or can_manage_branch(request.user, booking.showtime.hall.cinema))


@never_cache
def ticket(request: HttpRequest, code: str) -> HttpResponse:
    """The success page / e-ticket. The QR codes are only shown for a CONFIRMED (verified paid) booking."""
    booking = get_object_or_404(Booking.objects.select_related("showtime__movie", "showtime__hall__cinema", "user"),
                                code=code, is_box_office=False)
    if not can_see_booking(request, booking):
        if not request.user.is_authenticated:
            messages.info(request, _("Log in with the account that made this booking to see the e-ticket."))
            return redirect(f"{reverse('accounts:login')}?next={request.path}")
        raise PermissionDenied          # another customer's ticket: 403, nothing private is shown
    if booking.status == Booking.Status.PENDING and booking.user_id == request.user.id:
        return redirect("bookings:payment")                             # not paid yet: back to the payment step
    showtime = booking.showtime
    seats = booking.seat_labels
    context = step_context(6, showtime, [])
    context["summary"] = booking_summary(booking, seats)
    confirmed = booking.status == Booking.Status.CONFIRMED
    tickets = list(booking.tickets.order_by("id")) if booking.status != Booking.Status.UNPAID else []
    for t in tickets:
        t.seat_name = SEAT_TYPE_NAMES.get(t.seat_type, t.seat_type.title())
        t.qr = qr_image(ticket_codes.check_url(t)) if confirmed and t.status != Ticket.Status.VOID else ""
    context.update({
        "booking": booking, "tickets": tickets, "is_confirmed": confirmed,
        "payment": booking.payments.filter(is_booking_payment=True).first(),
        "checkin_opens": settings.CHECKIN_OPENS_MINUTES, "checkin_closes": settings.CHECKIN_CLOSES_MINUTES,
        "is_mine": owns_booking(request, booking),
        "recipient": ticket_recipient(booking),
        "first_name": booking.full_name.split()[0],
        "experience_info": EXPERIENCES[showtime.hall.experience],
    })
    return render(request, "bookings/ticket.html", context)


# ---------------------------------------------------------------- My Bookings
def my_bookings(request: HttpRequest) -> HttpResponse:
    form = FindBookingForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        booking = Booking.objects.filter(code=form.cleaned_data["code"], phone=form.cleaned_data["phone"], is_box_office=False,
                                         status__in=[Booking.Status.CONFIRMED, Booking.Status.CANCELLED]).first()
        if booking:
            remember_booking(request, booking.code)
            messages.success(request, _("Booking %(code)s was added to My Bookings.") % {"code": booking.code})
            return redirect("bookings:my_bookings")
        form.add_error(None, _("No booking matches this code and mobile number."))

    codes = request.session.get(MY_BOOKINGS, [])
    # The bookings of the account (on any device) and the ones made on this device
    mine = Q(code__in=codes)
    if request.user.is_authenticated:
        mine |= Q(user=request.user)
    bookings = list(Booking.objects.filter(mine, is_box_office=False,
                                           status__in=[Booking.Status.CONFIRMED, Booking.Status.CANCELLED])
                    .select_related("showtime__movie", "showtime__hall__cinema"))
    bookings.sort(key=lambda b: b.showtime.starts_at)
    upcoming = [b for b in bookings if b.is_upcoming]
    past = [b for b in bookings if not b.is_upcoming]
    past.sort(key=lambda b: b.showtime.starts_at, reverse=True)
    return render(request, "bookings/my_bookings.html", {"form": form, "upcoming": upcoming, "past": past})


def owns_booking(request, booking) -> bool:
    by_account = request.user.is_authenticated and booking.user_id == request.user.id
    return by_account or booking.code in request.session.get(MY_BOOKINGS, [])


@require_POST
def email_ticket(request: HttpRequest, code: str) -> HttpResponse:
    """Send the e-ticket again (owner only)."""
    booking = get_object_or_404(Booking.objects.select_related("showtime__movie", "showtime__hall__cinema", "user"),
                                code=code, is_box_office=False)
    if not owns_booking(request, booking):
        raise PermissionDenied
    if booking.status != Booking.Status.CONFIRMED:
        messages.error(request, _("Only a paid, confirmed booking can be emailed."))
    elif send_ticket_email(booking):
        messages.success(request, _("The e-ticket was sent to %(email)s.") % {"email": ticket_recipient(booking)})
    else:
        messages.error(request, _("The email could not be sent right now. Please try again in a few minutes."))
    return redirect("bookings:ticket", code=booking.code)


def cancel_booking(request: HttpRequest, code: str) -> HttpResponse:
    """GET: the confirmation page.  POST: cancel the booking and free the seats."""
    if request.method != "POST":
        booking = get_object_or_404(Booking.objects.select_related("showtime__movie", "showtime__hall__cinema"),
                                    code=code, is_box_office=False)
        if not owns_booking(request, booking):
            raise PermissionDenied
        if not booking.is_upcoming:
            messages.error(request, _("This booking can't be cancelled."))
            return redirect("bookings:my_bookings")
        return render(request, "bookings/cancel_confirm.html", {"booking": booking})
    booking = get_object_or_404(Booking, code=code, is_box_office=False)
    if not owns_booking(request, booking):
        messages.error(request, _("You can only cancel your own bookings."))
    elif not booking.is_upcoming:
        messages.error(request, _("This booking can't be cancelled."))
    else:
        # Tickets void, seats free, payment refunded (checkout.cancel_confirmed changes CONFIRMED once only)
        cancelled, refunded = checkout.cancel_confirmed(booking)
        if not cancelled:
            messages.error(request, _("This booking can't be cancelled."))
        else:
            messages.success(request, _("Booking %(code)s was cancelled. Seats %(seats)s are free again.")
                             % {"code": booking.code, "seats": booking.seats_text})
            if refunded:
                messages.info(request, _("%(total)s SAR was refunded to your card. Banks usually show it "
                                         "within 5 to 14 days.") % {"total": booking.total})
            elif refunded is False:
                messages.warning(request, _("Your refund could not be started automatically. Our team has been "
                                            "notified and will refund you."))
            if send_cancellation_email(booking, refunded):            # a failed email never undoes the cancel
                messages.info(request, _("We emailed the cancellation to %(email)s.") % {"email": ticket_recipient(booking)})
    return redirect("bookings:my_bookings")


# ---------------------------------------------------------------- ticket check-in at the hall entrance
@login_required
@permission_required("bookings.check_in_ticket", raise_exception=True)
def check_ticket_entry(request: HttpRequest) -> HttpResponse:
    """Type a ticket code or paste a scanned QR link."""
    form = TicketCheckForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ticket = ticket_codes.find_ticket(form.cleaned_data["code"], allow_plain_code=True)
        if ticket is None:
            form.add_error("code", _("No ticket matches this code, or the QR code is not genuine."))
        else:
            return redirect("bookings:check_ticket", signed=ticket_codes.signed_value(ticket))
    return render(request, "bookings/check_ticket.html", {"form": form})


@login_required
@permission_required("bookings.check_in_ticket", raise_exception=True)
@never_cache
def check_ticket(request: HttpRequest, signed: str) -> HttpResponse:
    """The page a scanned QR code opens. GET: is this ticket valid? POST: admit it (once)."""
    ticket = ticket_codes.find_ticket(signed)
    if ticket is None:
        return render(request, "bookings/check_ticket.html", {"form": TicketCheckForm(), "forged": True}, status=404)
    result = None
    if request.method == "POST":
        admitted, text = ticket_codes.admit(ticket, request.user)
        result = {"ok": admitted, "text": text}
        logger.info("Check-in %s seat %s by %s: %s", ticket.code, ticket.seat, request.user.username, text)
    problem = ticket_codes.entry_problem(ticket)
    return render(request, "bookings/check_ticket.html", {
        "form": TicketCheckForm(), "ticket": ticket, "booking": ticket.booking, "showtime": ticket.showtime,
        "problem": problem, "result": result, "signed": signed})


@login_required
@permission_required("bookings.check_in_ticket", raise_exception=True)
@never_cache
def ticket_scanner(request: HttpRequest) -> HttpResponse:
    """The door staff's scanner: the phone / tablet camera reads the QR codes and admits valid tickets by itself."""
    return render(request, "bookings/scanner.html", {
        "opens": settings.CHECKIN_OPENS_MINUTES, "closes": settings.CHECKIN_CLOSES_MINUTES})


@login_required
@permission_required("bookings.check_in_ticket", raise_exception=True)
@require_POST
def ticket_scan(request: HttpRequest) -> JsonResponse:
    """Called by scanner.js for every QR read. Admits the ticket if it is genuine, paid, unused and in its entry time.
    Only SIGNED codes are accepted here (a typed ticket code goes through the Check tickets page)."""
    try:
        text = str(json.loads(request.body or b"{}").get("code", ""))[:500]
    except (ValueError, AttributeError):
        text = ""
    ticket = ticket_codes.find_ticket(text)
    if ticket is None:
        logger.warning("Scan by %s: not a genuine ticket (%r)", request.user.username, text[:80])
        return JsonResponse({"ok": False, "status": "forged", "title": _("Not a genuine ticket"),
                             "text": _("This QR code was not made by ClassicCinema, or it was changed.")})
    admitted, message = ticket_codes.admit(ticket, request.user)
    status = "admitted" if admitted else ticket_codes.entry_status(ticket)[0]
    titles = {"admitted": _("Admitted"), "used": _("Already used"), "early": _("Too early"), "late": _("Too late"),
              "void": _("Cancelled ticket"), "unpaid": _("Not paid")}
    logger.info("Scan %s seat %s by %s: %s", ticket.code, ticket.seat, request.user.username, status)
    starts = timezone.localtime(ticket.showtime.starts_at)
    return JsonResponse({
        "ok": admitted, "status": status, "title": titles.get(status, _("Do not admit")), "text": message,
        "seat": ticket.seat, "code": ticket.code, "movie": ticket.showtime.movie.title,
        "hall": f"{ticket.showtime.hall.cinema.name} - {ticket.showtime.hall.name}",
        "starts": f"{date_format(starts, 'D j M')} - {date_format(starts, 'g:i A')}",
    })


# ---------------------------------------------------------------- the admin dashboard (bookings.view_booking)
def dashboard_context(request) -> dict:
    tabs = stats.sources()
    source = request.GET.get("source", stats.DEFAULT_SOURCE)
    if source not in tabs:
        source = stats.DEFAULT_SOURCE
    status = request.GET.get("status", "")
    latest = Booking.objects.filter(is_box_office=False).select_related("showtime__movie", "showtime__hall__cinema", "user")
    if status in Booking.Status.values:
        latest = latest.filter(status=status)
    sales = stats.daily_sales(source)
    return {
        "source": source, "sources": tabs, "totals": stats.totals(source), "live": stats.payments_summary(),
        "movies": stats.movies_table(source), "experiences": stats.experiences_table(source),
        "cinemas": stats.cinemas_table(source), "sales": stats.chart(sales),
        "sales_total": sum(r["total"] for r in sales),
        "page_obj": paginate(request, latest), "status": status, "statuses": Booking.Status.choices,
    }


@login_required
@permission_required("bookings.view_booking", raise_exception=True)
def reports(request: HttpRequest) -> HttpResponse:
    """The dashboard. Staff see it as their home page too (main.views.home)."""
    return render(request, "bookings/dashboard.html", dashboard_context(request))


# ---------------------------------------------------------------- AI: the sales report in plain words
REPORT_INSTRUCTIONS = (
    "You are the sales analyst of a cinema in Riyadh. Read these numbers (money in SAR) and write a short report "
    "for the manager: 3 to 5 short sentences. Say what sold best, which experience and cinema did best, how much the "
    "snacks added, and one practical idea. Use only the numbers given, don't invent any."
)


def report_numbers(context: dict) -> str:
    """The dashboard numbers as plain text for the AI (always in English, whatever the page's language)."""
    with translation.override("en"):
        t = context["totals"]
        live = context["live"]
        lines = [f"Sales shown: {context['sources'][context['source']]}",
                 f"Revenue {t['revenue']}, {t['bookings']} bookings (average {t['average']}), {t['tickets']} tickets "
                 f"({t['ticket_revenue']}), snacks {t['food']}, deal discounts {t['discounts']}, {t['cancelled']} cancelled",
                 f"Online payments: {live['paid_count']} paid, {live['refunded_count']} refunds, "
                 f"{live['checked_in']} of {live['tickets']} tickets used at the door",
                 "Movies (revenue, tickets): " + "; ".join(f"{m['title']} {m['revenue']}, {m['tickets']}"
                                                            for m in context["movies"][:8]),
                 "Experiences (tickets, ticket revenue, halls): " + "; ".join(
                     f"{e['name']} {e['tickets']}, {e['revenue']}, {e['halls']}" for e in context["experiences"]),
                 "Cinemas (revenue, tickets): " + "; ".join(f"{c['name']} {c['revenue']}, {c['tickets']}"
                                                            for c in context["cinemas"])]
    return "\n".join(lines)


@login_required
@permission_required("bookings.view_booking", raise_exception=True)
@require_POST
def ai_report(request: HttpRequest) -> HttpResponse:
    """The "Write the report" button on the dashboard (POST, so a link can't spend AI money)."""
    context = dashboard_context(request)
    context["ai_report"] = ai.ask_ai(f"{REPORT_INSTRUCTIONS} {ai.answer_language()}", report_numbers(context))
    context["ai_report_failed"] = not context["ai_report"]
    return render(request, "bookings/dashboard.html", context)


# ---------------------------------------------------------------- the team: a movie's showtimes (Edit Movie page)

@login_required
@permission_required("bookings.add_showtime", raise_exception=True)
@require_POST
def add_showtimes(request: HttpRequest, movie_id: int) -> HttpResponse:
    from bookings.schedule import ScheduleForm, panel_context
    from movies.forms import GalleryForm, MovieForm
    from movies.models import Movie
    from movies.views import render_edit_page
    movie = get_object_or_404(Movie, id=movie_id)
    form = ScheduleForm(request.POST, movie=movie)
    if form.is_valid():
        added = form.save()
        messages.success(request, ngettext("%(count)s showtime added.", "%(count)s showtimes added.", len(added))
                         % {"count": len(added)})
        return redirect(reverse("movies:edit", args=[movie.id]) + "#showtimes")
    # the Edit page again, with the errors of the Showtimes form
    return render_edit_page(request, movie, MovieForm(instance=movie), GalleryForm(movie=movie), schedule_form=form)


@login_required
@permission_required("bookings.delete_showtime", raise_exception=True)
@require_POST
def delete_showtime(request: HttpRequest, showtime_id: int) -> HttpResponse:
    show = get_object_or_404(Showtime.objects.select_related("movie"), id=showtime_id)
    back = reverse("movies:edit", args=[show.movie_id]) + "#showtimes"
    if show.is_past:
        messages.error(request, _("This showtime has already started."))
    elif show.booked_seats.exists() or show.bookings.filter(status=Booking.Status.CONFIRMED).exists():
        # deleting it would delete its bookings and tickets too
        messages.error(request, _("Seats are sold for this showtime, so it can't be deleted."))
    else:
        show.delete()
        messages.success(request, _("The showtime was deleted."))
    return redirect(back)
