"""The booking confirmation email, sent by the server after the payment was verified.

It goes through Gmail's SMTP server with the account in .env (SMTP_USER and SMTP_PASSWORD, a Google App Password).
Without them (or with OTP_LOG_TO_CONSOLE=True) the email is printed in the terminal instead.

Every picture (logo, "Booking Confirmed" header, movie poster, one QR code per ticket) is put INSIDE the email
(cid: images), so it shows without any image host, from a PC or a server, and keeps working later.
Every try is saved (EmailDelivery) and logged. A failed email never changes the booking: it stays confirmed, and the
email can be sent again from the e-ticket page or with `python manage.py send_pending_tickets`.
The email has no card details at all.
"""

import io
import ipaddress
import logging
import re
import smtplib
import time
from email.mime.image import MIMEImage
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from PIL import Image

from bookings import tickets as ticket_codes
from bookings.layouts import SEAT_TYPE_NAMES
from bookings.models import Booking, EmailDelivery
from bookings.qr import qr_png
from main.mail_api import EmailAPIRejected

logger = logging.getLogger("bookings.payments")


class EmailNotSent(Exception):
    pass


def ticket_recipient(booking) -> str:
    """The email typed at checkout (the account's email if it was left empty)."""
    if booking.email:
        return booking.email
    return booking.user.email if booking.user_id and booking.user.email else ""


def provider() -> str:
    """How the emails leave: "console", "smtp" (Gmail) or "mailjet" (the HTTPS API, on the server)."""
    if settings.EMAIL_LOG_TO_CONSOLE:
        return "console"
    return "mailjet" if getattr(settings, "EMAIL_PROVIDER", "") == "mailjet" else "smtp"


def site_url(path: str) -> str:
    return settings.SITE_URL.rstrip("/") + path


def site_is_public() -> bool:
    """False when SITE_URL is this computer or a home / office network."""
    host = (urlparse(settings.SITE_URL).hostname or "").lower()
    if host in ("", "localhost") or host.endswith((".local", ".localhost")):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True                                   # a domain name
    return not (address.is_private or address.is_loopback or address.is_unspecified)


TUNNEL_DOMAINS = (".trycloudflare.com", ".ngrok-free.app", ".ngrok.app", ".ngrok.io", ".loca.lt", ".serveo.net")


def links_allowed() -> bool:
    """Links in the email only to a stable public address. Gmail's spam filter distrusts links to temporary tunnel
    addresses (often used by phishing), and they stop working when the tunnel restarts anyway."""
    host = (urlparse(settings.SITE_URL).hostname or "").lower()
    return site_is_public() and not host.endswith(TUNNEL_DOMAINS)


def email_context(booking) -> dict:
    from bookings.views import booking_summary       # here, to avoid a circular import

    showtime = booking.showtime
    summary = booking_summary(booking, booking.seat_labels)
    tickets = list(booking.tickets.exclude(status="void").order_by("id"))
    for index, ticket in enumerate(tickets):
        ticket.cid = f"qr{index}"
        ticket.qr_src = f"cid:qr{index}"
        ticket.seat_name = SEAT_TYPE_NAMES.get(ticket.seat_type, ticket.seat_type.title())
    return {
        "booking": booking, "showtime": showtime, "movie": showtime.movie, "hall": showtime.hall,
        "cinema": showtime.hall.cinema, "summary": summary, "tickets": tickets,
        "ticket_url": site_url(reverse("bookings:ticket", args=[booking.code])),
        "first_name": booking.full_name.split()[0], "starts_at": timezone.localtime(showtime.starts_at),
        "seats": booking.seat_labels, "site_url": settings.SITE_URL.rstrip("/"),
        "logo_src": "cid:logo", "header_src": "cid:header",
        "poster_src": "cid:poster" if poster_bytes(showtime.movie) else "",
        "show_links": links_allowed(),
        "checkin_opens": settings.CHECKIN_OPENS_MINUTES, "checkin_closes": settings.CHECKIN_CLOSES_MINUTES,
        "paid_at": timezone.localtime(booking.paid_at) if booking.paid_at else None,
        "lang": translation.get_language(), "rtl": translation.get_language_bidi(),
        "start": "right" if translation.get_language_bidi() else "left",
        "end": "left" if translation.get_language_bidi() else "right",
    }


def poster_bytes(movie) -> bytes:
    """The movie poster as a small JPEG (260 px wide = sharp at 130 px), or b"" when there is none.
    Read from the storage (R2 / S3, Cloudinary or the media folder), or from the local media folder for a poster saved
    before the cloud storage was set up. Kept on the movie object, so it is read once per email."""
    if hasattr(movie, "_email_poster"):
        return movie._email_poster
    data = b""
    poster = movie.featured_image
    if poster:
        local = Path(settings.MEDIA_ROOT) / poster.name
        try:
            if local.is_file():
                data = local.read_bytes()
            else:
                with poster.open("rb") as file:
                    data = file.read()
            image = Image.open(io.BytesIO(data))
            if image.mode not in ("RGB", "L"):
                background = Image.new("RGB", image.size, (250, 245, 238))
                background.paste(image.convert("RGBA"), mask=image.convert("RGBA").split()[-1])
                image = background
            if image.width > 260:
                image = image.resize((260, round(image.height * 260 / image.width)), Image.LANCZOS)
            out = io.BytesIO()
            image.convert("RGB").save(out, format="JPEG", quality=85, optimize=True)
            data = out.getvalue()
        except Exception as error:                   # no poster is better than no email
            logger.warning("Poster of %s not added to the email: %s", movie.title, error)
            data = b""
    movie._email_poster = data
    return data


def subject_for(booking) -> str:
    return _("Booking confirmed: %(title)s (%(code)s)") % {"title": booking.showtime.movie.title, "code": booking.code}


def compact_html(html: str) -> str:
    """Remove the indentation and template comments: a smaller email (Gmail clips the HTML of an email at 102 KB)."""
    html = re.sub(r"<!--(?!\[if).*?-->", "", html, flags=re.S)
    return re.sub(r">[ \t]*\n\s*<", "><", html).strip()          # only line breaks between tags


# ---------------------------------------------------------------- the email (Gmail SMTP, or the terminal)
def inline_image(data: bytes, cid: str, subtype: str = "png") -> MIMEImage:
    image = MIMEImage(data, _subtype=subtype)
    image.add_header("Content-ID", f"<{cid}>")
    image.add_header("Content-Disposition", "inline", filename=f"{cid}.{subtype}")
    return image


def build_email(booking, kind: str = EmailDelivery.Kind.TICKETS, **extra) -> EmailMultiAlternatives:
    """The confirmation with the QR tickets, or (kind "cancelled") the cancellation. Pictures inside the email."""
    context = email_context(booking) | extra
    template = "ticket" if kind == EmailDelivery.Kind.TICKETS else "cancelled"
    text = render_to_string(f"bookings/email/{template}.txt", context)
    html = compact_html(render_to_string(f"bookings/email/{template}.html", context))
    subject = subject_for(booking) if kind == EmailDelivery.Kind.TICKETS else \
        _("Booking cancelled: %(title)s (%(code)s)") % {"title": booking.showtime.movie.title, "code": booking.code}
    message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [ticket_recipient(booking)])
    message.attach_alternative(html, "text/html")
    message.mixed_subtype = "related"           # the images belong to the HTML (shown inside it, not as attachments)
    pictures = [("main/img/email-logo.png", "logo", "png")]
    if kind == EmailDelivery.Kind.TICKETS:
        for ticket in context["tickets"]:
            message.attach(inline_image(qr_png(ticket_codes.check_url(ticket)), ticket.cid))
        header = "main/img/email-header-ar.jpg" if translation.get_language_bidi() else "main/img/email-header.jpg"
        pictures.append((header, "header", "jpeg"))           # the "Booking Confirmed" picture in the email's language
    for path, cid, subtype in pictures:
        found = finders.find(path)
        if found:
            with open(found, "rb") as file:
                message.attach(inline_image(file.read(), cid, subtype))
    if context["poster_src"]:
        message.attach(inline_image(poster_bytes(booking.showtime.movie), "poster", "jpeg"))
    return message


def send_message(message) -> None:
    for attempt in (1, 2):                       # one more try after a short network problem
        try:
            message.send()
            return
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, EmailAPIRejected) as error:
            raise EmailNotSent(str(error)) from error          # a wrong password or address: trying again won't help
        except (smtplib.SMTPException, OSError) as error:
            if attempt == 2:
                raise EmailNotSent(str(error)) from error
            time.sleep(1)


# ---------------------------------------------------------------- send
def deliver(booking, kind: str, **extra) -> bool:
    """Build and send one email, and save the try (EmailDelivery). True if it was sent."""
    recipient = ticket_recipient(booking)
    if not recipient:
        return False
    via = provider()
    try:
        with translation.override(booking.language or settings.LANGUAGE_CODE):   # the customer's language
            message = build_email(booking, kind, **extra)
        send_message(message)
    except EmailNotSent as error:
        EmailDelivery.objects.create(booking=booking, kind=kind, provider=via, recipient=recipient,
                                     status=EmailDelivery.Status.FAILED, error=str(error)[:2000])
        logger.error("Email (%s) of %s to %s FAILED (%s): %s", kind, booking.code, recipient, via, error)
        return False
    EmailDelivery.objects.create(booking=booking, kind=kind, provider=via, recipient=recipient,
                                 status=EmailDelivery.Status.SENT)
    logger.info("Email (%s) of %s sent to %s (%s)", kind, booking.code, recipient, via)
    return True


def load(booking):
    return Booking.objects.select_related("showtime__movie", "showtime__hall__cinema", "user").get(pk=booking.pk)


def send_ticket_email(booking) -> bool:
    """Email the confirmation and the QR tickets. True if it was sent. Only for a confirmed (verified) booking."""
    booking = load(booking)
    if booking.status != Booking.Status.CONFIRMED:
        return False
    if not deliver(booking, EmailDelivery.Kind.TICKETS):
        return False
    Booking.objects.filter(pk=booking.pk).update(ticket_emailed_at=timezone.now())
    return True


def send_cancellation_email(booking, refunded) -> bool:
    """Tell the customer their booking was cancelled, and what happened to the money.
    refunded: True (refunded), False (the refund failed: the team will do it) or None (no online payment)."""
    booking = load(booking)
    if booking.status != Booking.Status.CANCELLED:
        return False
    return deliver(booking, EmailDelivery.Kind.CANCELLED, refunded=refunded, cancelled_at=timezone.localtime())
