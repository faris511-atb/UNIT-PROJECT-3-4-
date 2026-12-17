"""Tickets: one per seat, issued only after the payment was verified.

The QR code of a ticket is a link to the check-in page with the ticket code SIGNED with the site's SECRET_KEY
("TK7F3A91C2E4:<signature>"). Nobody can make a valid QR code without the key, and the QR holds no name, email,
phone or payment detail. The door staff scan it, see the ticket, and press Admit: a ticket can be admitted once.
"""

import secrets
from datetime import timedelta
from urllib.parse import unquote, urlparse

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.formats import date_format

from bookings.layouts import seat_sort_key, seat_type, split_label
from bookings.models import Booking, Ticket

SIGNER = signing.Signer(salt="classiccinema.ticket.v1")


def entry_window():
    """A ticket is let in from CHECKIN_OPENS_MINUTES before the show until CHECKIN_CLOSES_MINUTES after it starts
    (.env, default 60 and 30)."""
    return (timedelta(minutes=settings.CHECKIN_OPENS_MINUTES), timedelta(minutes=settings.CHECKIN_CLOSES_MINUTES))


def new_ticket_code() -> str:
    while True:
        code = "TK" + secrets.token_hex(5).upper()
        if not Ticket.objects.filter(code=code).exists():
            return code


def issue_tickets(booking) -> list[Ticket]:
    """One ticket per seat. Safe to call twice: the UniqueConstraint (booking, seat) and get_or_create
    make sure a seat never gets a second ticket."""
    experience = booking.showtime.hall.experience
    tickets = []
    for label in sorted(booking.seat_labels, key=seat_sort_key):
        ticket, _created = Ticket.objects.get_or_create(booking=booking, seat=label, defaults={
            "showtime_id": booking.showtime_id, "code": new_ticket_code(),
            "seat_type": seat_type(experience, split_label(label)[0])})
        tickets.append(ticket)
    return tickets


def void_tickets(booking) -> int:
    return booking.tickets.filter(status=Ticket.Status.VALID).update(status=Ticket.Status.VOID)


def signed_value(ticket) -> str:
    return SIGNER.sign(ticket.code)


def check_url(ticket) -> str:
    """What the QR code holds: the check-in page of this ticket (only staff can open it)."""
    return settings.SITE_URL.rstrip("/") + reverse("bookings:check_ticket", args=[signed_value(ticket)])


def find_ticket(text: str, allow_plain_code: bool = False):
    """The ticket of a scanned QR (the link or the signed value), or of a typed ticket code (staff only).
    None when the signature is wrong or nothing matches."""
    text = unquote((text or "").strip())
    if "/" in text:                                  # a full link: keep the last part of the path
        text = [part for part in urlparse(text).path.split("/") if part][-1:] or [""]
        text = text[0]
    if ":" in text:
        try:
            code = SIGNER.unsign(text)
        except signing.BadSignature:
            return None
    elif allow_plain_code:
        code = text.upper()
    else:
        return None
    return (Ticket.objects.select_related("booking", "showtime__movie", "showtime__hall__cinema", "checked_in_by")
            .filter(code=code).first())


def entry_status(ticket) -> tuple[str, str]:
    """(status, text): status is "ok", "unpaid", "used", "void", "early" or "late"."""
    if ticket.booking.status != Booking.Status.CONFIRMED:
        return "unpaid", _("This booking is not paid or was cancelled.")
    if ticket.status == Ticket.Status.USED:
        return "used", _("Already used at %(time)s.") % {"time": date_format(timezone.localtime(ticket.used_at), "H:i, j M")}
    if ticket.status == Ticket.Status.VOID:
        return "void", _("This ticket was cancelled.")
    opens_before, closes_after = entry_window()
    now = timezone.now()
    starts = ticket.showtime.starts_at
    local = timezone.localtime(starts)
    if now < starts - opens_before:
        opens = timezone.localtime(starts - opens_before)
        opens_at = date_format(opens, "g:i A") if opens.date() == timezone.localdate() else date_format(opens, "g:i A, D j M")
        return "early", _("Too early: this ticket is for %(show)s. Entry opens at %(opens)s.") % {
            "show": date_format(local, "D j M, g:i A"), "opens": opens_at}
    if now > starts + closes_after:
        return "late", _("Too late: this show started at %(show)s and entry has closed.") % {
            "show": date_format(local, "D j M, g:i A")}
    return "ok", ""


def entry_problem(ticket) -> str:
    """Why this ticket can't come in now ("" when it can)."""
    return entry_status(ticket)[1]


def admit(ticket, user) -> tuple[bool, str]:
    """Mark the ticket used. The UPDATE only matches a VALID ticket, so two scans at the same moment can't both
    get in (the second one updates 0 rows)."""
    problem = entry_problem(ticket)
    if problem:
        return False, problem
    with transaction.atomic():
        updated = Ticket.objects.filter(pk=ticket.pk, status=Ticket.Status.VALID,
                                        booking__status=Booking.Status.CONFIRMED).update(
            status=Ticket.Status.USED, used_at=timezone.now(), checked_in_by=user)
    ticket.refresh_from_db()
    if updated != 1:
        return False, entry_problem(ticket) or _("This ticket can't be used.")
    return True, _("Admitted: seat %(seat)s.") % {"seat": ticket.seat}
