"""Holding seats, verifying Moyasar payments and confirming bookings.

The rules:
- When the customer reaches the payment step, their seats are HELD: a PENDING booking with BookingSeat rows, so nobody
  else can buy them (the UniqueConstraint on showtime + seat). The hold ends after BOOKING_HOLD_MINUTES.
- A booking is CONFIRMED, and its tickets made, only after the server fetched the payment from Moyasar with the secret
  key and checked its status ("paid"), amount and currency. The browser's redirect and its "?status=paid" are never
  trusted. The callback page, the webhook and the reconcile command all go through apply_payment().
- apply_payment() is idempotent: the same payment checked twice (callback + webhook) confirms once, makes the tickets
  once and sends one email. A second payment for an already paid booking is refunded.
"""

import logging
from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils import translation

from bookings import moyasar
from bookings.layouts import seat_price, seat_sort_key, seat_type, split_label
from bookings.models import Booking, BookingItem, BookingSeat, Payment, Showtime
from bookings.tickets import issue_tickets, void_tickets

logger = logging.getLogger("bookings.payments")


class SeatTaken(Exception):
    """A seat was booked (or is held) by someone else."""


class CheckoutExpired(Exception):
    """The checkout was left open too long: choose the seats again."""


def hold_time() -> timedelta:
    return timedelta(minutes=settings.BOOKING_HOLD_MINUTES)


def max_checkout_time() -> timedelta:
    """A checkout can be kept alive (hold renewed) up to 3 holds long, then the seats must be chosen again."""
    return hold_time() * 3


# ---------------------------------------------------------------- seat holds
def release_seats(booking, status: str) -> None:
    booking.seats.all().delete()
    booking.status = status
    booking.hold_expires_at = None
    booking.save(update_fields=["status", "hold_expires_at"])


def release_expired_holds(showtime=None) -> int:
    """Free the seats of PENDING bookings whose hold has ended. Called before the seat map is drawn and before
    seats are held, so a forgotten checkout never blocks a seat for long."""
    expired = Booking.objects.filter(status=Booking.Status.PENDING, hold_expires_at__lt=timezone.now())
    if showtime is not None:
        expired = expired.filter(showtime=showtime)
    released = 0
    for booking_id in list(expired.values_list("id", flat=True)):
        with transaction.atomic():
            # Only the one that changes PENDING -> UNPAID deletes the seats (another request may be confirming it)
            changed = Booking.objects.filter(id=booking_id, status=Booking.Status.PENDING,
                                             hold_expires_at__lt=timezone.now()).update(
                status=Booking.Status.UNPAID, hold_expires_at=None)
            if changed:
                BookingSeat.objects.filter(booking_id=booking_id).delete()
                released += 1
                logger.info("Hold of booking id=%s expired: seats released", booking_id)
    return released


def _take_seats(booking, showtime, seats) -> None:
    """Make the BookingSeat rows (inside a transaction that locked the showtime). Raises SeatTaken."""
    taken = set(BookingSeat.objects.filter(showtime=showtime, seat__in=seats)
                .exclude(booking=booking).values_list("seat", flat=True))
    if taken:
        raise SeatTaken(", ".join(sorted(taken, key=seat_sort_key)))
    have = set(booking.seats.values_list("seat", flat=True))
    experience = showtime.hall.experience
    for label in seats:
        if label in have:
            continue
        # The UniqueConstraint (showtime + seat) stops a seat being sold twice, even at the same second
        BookingSeat.objects.create(booking=booking, showtime=showtime, seat=label,
                                   seat_type=seat_type(experience, split_label(label)[0]),
                                   price=seat_price(experience, label))


def hold_seats(*, showtime, seats, summary, customer, user, code, language="ar") -> Booking:
    """Make a PENDING booking that holds the seats for BOOKING_HOLD_MINUTES. Raises SeatTaken."""
    release_expired_holds(showtime)
    try:
        with transaction.atomic():
            # Lock the showtime row so two customers holding seats of the same show wait for each other
            Showtime.objects.select_for_update().get(id=showtime.id)
            booking = Booking.objects.create(
                code=code, showtime=showtime, user=user, full_name=customer["full_name"], phone=customer["phone"],
                email=customer["email"], seats_text=", ".join(seats), status=Booking.Status.PENDING,
                hold_expires_at=timezone.now() + hold_time(),
                tickets_total=summary["tickets_total"], food_total=summary["food_total"], discount=summary["discount"],
                offer_name=summary["offer"].name if summary["offer"] else "", total=summary["total"],
                language=language,
            )
            for line in summary["food"]:
                with translation.override("en"):                   # saved in English, translated when shown
                    size = str(line["size_name"])
                BookingItem.objects.create(booking=booking, item=line["item"], name=line["item"].name,
                                           size=size, quantity=line["quantity"], unit_price=line["unit"])
            _take_seats(booking, showtime, seats)
    except IntegrityError as error:
        raise SeatTaken("a seat you chose") from error
    logger.info("Booking %s: seats %s held until %s (total %s SAR)", booking.code, booking.seats_text,
                timezone.localtime(booking.hold_expires_at).strftime("%H:%M"), booking.total)
    return booking


def renew_hold(booking) -> Booking:
    """Right before the customer pays: make sure the seats are still theirs and the hold lasts long enough for
    3-D Secure. Takes the seats again if the hold had ended and they are still free. Raises SeatTaken,
    CheckoutExpired."""
    if timezone.now() - booking.created_at > max_checkout_time():
        raise CheckoutExpired()
    try:
        with transaction.atomic():
            Showtime.objects.select_for_update().get(id=booking.showtime_id)
            booking = Booking.objects.select_for_update().get(pk=booking.pk)
            if booking.status not in (Booking.Status.PENDING, Booking.Status.UNPAID):
                return booking
            _take_seats(booking, booking.showtime, booking.seat_labels)
            booking.status = Booking.Status.PENDING
            booking.hold_expires_at = timezone.now() + hold_time()
            booking.save(update_fields=["status", "hold_expires_at"])
    except IntegrityError as error:
        raise SeatTaken("a seat you chose") from error
    return booking


def abandon(booking, reason: str) -> bool:
    """The customer left the checkout (changed the seats or snacks, or pressed Cancel): free the seats."""
    with transaction.atomic():
        changed = Booking.objects.filter(pk=booking.pk, status=Booking.Status.PENDING).update(
            status=Booking.Status.UNPAID, hold_expires_at=None)
        if changed:
            BookingSeat.objects.filter(booking=booking).delete()
    if changed:
        logger.info("Booking %s abandoned (%s): seats released", booking.code, reason)
    return bool(changed)


# ---------------------------------------------------------------- payments
@dataclass
class Outcome:
    """What apply_payment() found. result is one of:
    confirmed, already_paid, failed, pending, duplicate_refunded, seats_lost, mismatch, refunded, unknown"""

    result: str
    booking: Booking | None = None
    payment: Payment | None = None
    message: str = ""
    newly_confirmed: bool = False
    refunded: bool = field(default=False)


def _card_last4(source: dict) -> str:
    number = "".join(ch for ch in str(source.get("number") or "") if ch.isdigit())
    return number[-4:] if len(number) >= 4 else ""


def _copy_from_moyasar(payment: Payment, data: dict) -> None:
    source = data.get("source") or {}
    payment.status = data.get("status") or payment.status
    payment.amount = int(data.get("amount") or 0)
    payment.currency = (data.get("currency") or "").upper()[:3]
    payment.method = str(source.get("type") or "")[:20]
    payment.card_company = str(source.get("company") or "")[:20]
    payment.card_last4 = _card_last4(source)
    payment.message = str(source.get("message") or data.get("message") or "")[:255]
    payment.live = bool(data.get("live", moyasar.is_live()))
    payment.verified_at = timezone.now()


def fetch_and_apply(payment_id: str, booking=None, source: str = "callback") -> Outcome:
    """Fetch the payment from Moyasar (secret key) and apply it. Raises moyasar.MoyasarError if the API can't be
    reached: nothing is changed then, and the caller can try again later."""
    data = moyasar.fetch_payment(payment_id)
    return apply_payment(data, booking=booking, source=source)


def apply_payment(data: dict, booking=None, source: str = "") -> Outcome:
    """`data` is the payment object fetched from Moyasar's API. `booking` is the booking the caller expects
    (the callback URL's booking), or None (webhook: found from the saved payment or the metadata)."""
    payment_id = str(data.get("id") or "")
    saved = Payment.objects.select_related("booking").filter(moyasar_id=payment_id).first()
    code = str((data.get("metadata") or {}).get("booking_code") or "")
    target = saved.booking if saved else Booking.objects.filter(code=code).first() if code else None
    if target is None:
        logger.error("[%s] payment %s (%s) matches no booking (metadata %r)", source, payment_id, data.get("status"), code)
        return Outcome("unknown", message=_("This payment does not belong to a booking of this site."))
    if booking is not None and target.pk != booking.pk:
        logger.error("[%s] payment %s belongs to %s, not %s", source, payment_id, target.code, booking.code)
        return Outcome("mismatch", booking=booking, message=_("This payment belongs to another booking."))

    to_refund = None
    with transaction.atomic():
        booking = Booking.objects.select_for_update().select_related("showtime__hall").get(pk=target.pk)
        payment, created = Payment.objects.select_for_update().get_or_create(moyasar_id=payment_id,
                                                                             defaults={"booking": booking})
        previous = payment.status
        _copy_from_moyasar(payment, data)
        payment.save()
        if created or previous != payment.status:
            logger.info("[%s] payment %s for %s: %s, %.2f %s, %s %s", source, payment_id, booking.code, payment.status,
                        payment.amount_sar, payment.currency, payment.method, payment.message)

        # 1. The amount and currency must be exactly the booking's (the form's amount could be edited in the browser)
        if payment.amount != booking.amount_halalas or payment.currency != settings.CURRENCY:
            logger.error("[%s] payment %s: amount %s %s does not match booking %s (%s %s)", source, payment_id,
                         payment.amount, payment.currency, booking.code, booking.amount_halalas, settings.CURRENCY)
            if payment.is_success:
                to_refund = (payment, "The amount or currency did not match the booking.")
            outcome = Outcome("mismatch", booking, payment, _("The payment amount did not match your booking. "
                                                                "Any money taken is being refunded."))
        # 2. Not paid (yet)
        elif not payment.is_success:
            if payment.status == Payment.Status.FAILED:
                outcome = Outcome("failed", booking, payment, payment.message or _("The payment was declined."))
            elif payment.status in (Payment.Status.REFUNDED, Payment.Status.VOIDED):
                outcome = Outcome("refunded", booking, payment, _("This payment was refunded."))
            else:
                outcome = Outcome("pending", booking, payment, _("The payment is not finished yet."))
        # 3. Paid, and this payment already paid the booking (callback and webhook both arrive): nothing to do
        elif payment.is_booking_payment:
            outcome = Outcome("already_paid", booking, payment)
        # 4. Paid, but the booking was already paid by another payment: a duplicate, give it back
        elif booking.status in (Booking.Status.CONFIRMED, Booking.Status.CANCELLED) or \
                booking.payments.filter(is_booking_payment=True).exists():
            to_refund = (payment, f"Duplicate payment: booking {booking.code} was already paid.")
            outcome = Outcome("duplicate_refunded", booking, payment,
                              _("This booking was already paid, so the extra payment is being refunded."))
        # 5. Paid, and the booking is waiting for it: confirm
        else:
            outcome = _confirm(booking, payment, source)
            if outcome.result == "seats_lost":
                to_refund = (payment, "The seats were taken by someone else after the hold ended.")

    if to_refund:
        outcome.refunded = refund(*to_refund)
    return outcome


def _confirm(booking, payment, source) -> Outcome:
    """Inside apply_payment's transaction."""
    seats = booking.seat_labels
    held = set(booking.seats.values_list("seat", flat=True))
    if held != set(seats):
        # The hold ended before the payment came back (slow 3-D Secure). Take the seats again if they are free.
        try:
            with transaction.atomic():
                Showtime.objects.select_for_update().get(id=booking.showtime_id)
                _take_seats(booking, booking.showtime, seats)
        except (SeatTaken, IntegrityError):
            Booking.objects.filter(pk=booking.pk).update(status=Booking.Status.UNPAID, hold_expires_at=None)
            BookingSeat.objects.filter(booking=booking).delete()
            booking.refresh_from_db()
            logger.warning("[%s] booking %s paid after its hold ended and the seats were taken", source, booking.code)
            return Outcome("seats_lost", booking, payment, _("Your payment arrived after the seat hold ended and "
                                                             "someone else booked these seats. Your payment is being "
                                                             "refunded in full."))

    # Only one request can change the status to CONFIRMED (the UPDATE matches PENDING / UNPAID only)
    now = timezone.now()
    changed = Booking.objects.filter(pk=booking.pk, status__in=[Booking.Status.PENDING, Booking.Status.UNPAID]).update(
        status=Booking.Status.CONFIRMED, paid_at=now, hold_expires_at=None, card_last4=payment.card_last4)
    if not changed:
        return Outcome("already_paid", booking, payment)
    payment.is_booking_payment = True          # the UniqueConstraint allows one per booking
    payment.save(update_fields=["is_booking_payment"])
    booking.refresh_from_db()
    issue_tickets(booking)
    logger.info("[%s] booking %s CONFIRMED by payment %s: %d tickets", source, booking.code, payment.moyasar_id,
                len(seats))
    return Outcome("confirmed", booking, payment, newly_confirmed=True)


def refund(payment, reason: str) -> bool:
    """Refund through Moyasar. If it can't be done, the payment is flagged needs_attention for the team."""
    payment.refund_reason = reason[:255]
    try:
        data = moyasar.refund_payment(payment.moyasar_id)
    except moyasar.MoyasarError as error:
        payment.needs_attention = True
        payment.save(update_fields=["refund_reason", "needs_attention", "updated_at"])
        logger.error("Refund of %s FAILED (%s): %s", payment.moyasar_id, reason, error)
        return False
    payment.status = data.get("status") or Payment.Status.REFUNDED
    payment.needs_attention = payment.status not in (Payment.Status.REFUNDED, Payment.Status.VOIDED)
    payment.save(update_fields=["status", "refund_reason", "needs_attention", "updated_at"])
    logger.info("Payment %s refunded (%s): %s", payment.moyasar_id, reason, payment.status)
    return not payment.needs_attention


def cancel_confirmed(booking) -> tuple[bool, bool | None]:
    """The owner cancels a confirmed booking: tickets void, seats free, payment refunded.
    Returns (cancelled, refunded) where refunded is None when there was no online payment (old demo bookings)."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking.pk)
        changed = Booking.objects.filter(pk=booking.pk, status=Booking.Status.CONFIRMED).update(
            status=Booking.Status.CANCELLED)
        if not changed:
            return False, None
        booking.seats.all().delete()
        void_tickets(booking)
        paying = booking.payments.filter(is_booking_payment=True, status__in=Payment.SUCCESS).first()
    logger.info("Booking %s cancelled by its owner", booking.code)
    if paying is None:
        return True, None
    return True, refund(paying, f"Booking {booking.code} cancelled by the customer.")
