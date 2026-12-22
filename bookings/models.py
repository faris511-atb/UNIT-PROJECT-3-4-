from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from bookings.layouts import EXPERIENCES, capacity, price_from
from movies.models import Movie
from django.utils.translation import gettext_lazy as _


class Cinema(models.Model):
    """A cinema in Riyadh, e.g. ClassicCinema U Walk."""

    name = models.CharField(max_length=100)
    area = models.CharField(max_length=100, help_text=_("The mall or place, e.g. U Walk"))
    district = models.CharField(max_length=100, help_text=_("e.g. Al Raed, Riyadh"))
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Hall(models.Model):
    class Experience(models.TextChoices):
        STANDARD = "standard", _("Standard")
        IMAX = "imax", _("IMAX")
        SUITES = "suites", _("Suites")

    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE, related_name="halls")
    name = models.CharField(max_length=50)                   # e.g. "Hall 3"
    experience = models.CharField(max_length=10, choices=Experience.choices)

    class Meta:
        ordering = ["cinema__name", "name"]

    def __str__(self) -> str:
        return f"{self.cinema.name} - {self.name} ({self.get_experience_display()})"

    @property
    def capacity(self) -> int:
        return capacity(self.experience)

    @property
    def price_from(self) -> int:
        return price_from(self.experience)

    @property
    def info(self) -> dict:
        return EXPERIENCES[self.experience]


class Showtime(models.Model):
    """One showing of a movie in a hall, at a date and time."""

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="showtimes")
    hall = models.ForeignKey(Hall, on_delete=models.CASCADE, related_name="showtimes")
    starts_at = models.DateTimeField()

    class Meta:
        ordering = ["starts_at"]
        constraints = [models.UniqueConstraint(fields=["hall", "starts_at"], name="one_showtime_per_hall_time")]

    def __str__(self) -> str:
        return f"{self.movie.title} - {self.hall} - {timezone.localtime(self.starts_at):%a %d %b %H:%M}"

    @property
    def is_past(self) -> bool:
        return self.starts_at <= timezone.now()


class Booking(models.Model):
    """An online booking goes PENDING (seats held while the customer pays) -> CONFIRMED (the backend verified the
    payment with Moyasar) or UNPAID (the payment failed / was cancelled / the hold expired, and the seats are free).
    A confirmed booking can be CANCELLED later by its owner (the seats are freed and the payment is refunded)."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Awaiting payment")
        CONFIRMED = "confirmed", _("Confirmed")
        CANCELLED = "cancelled", _("Cancelled")
        UNPAID = "unpaid", _("Not paid")

    code = models.CharField(max_length=12, unique=True)
    showtime = models.ForeignKey(Showtime, on_delete=models.CASCADE, related_name="bookings")
    # ForeignKey: the account that made the booking (user.bookings.all()). Empty for old and box office bookings.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="bookings")
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    seats_text = models.CharField(max_length=300)            # "E7, E8" (kept even after a cancel)
    tickets_total = models.PositiveIntegerField(default=0)   # SAR, VAT included
    food_total = models.PositiveIntegerField(default=0)
    discount = models.PositiveIntegerField(default=0)        # the deal (e.g. Couple Deal)
    offer_name = models.CharField(max_length=80, blank=True)
    total = models.PositiveIntegerField()
    card_last4 = models.CharField(max_length=4, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    is_box_office = models.BooleanField(default=False)       # sample seats sold at the box office (seed data)
    ticket_emailed_at = models.DateTimeField(null=True, blank=True)   # when the e-ticket was sent by email
    language = models.CharField(max_length=5, default="ar")          # the site's language when booked: the emails use it
    # While PENDING, the seats are held (BookingSeat rows exist) until this time; then anyone can book them again.
    hold_expires_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)             # when the backend verified the payment
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.code} - {self.full_name}"

    @property
    def is_upcoming(self) -> bool:
        return self.status == self.Status.CONFIRMED and not self.showtime.is_past

    @property
    def seat_count(self) -> int:
        return len([s for s in self.seats_text.split(",") if s.strip()])

    @property
    def seat_labels(self) -> list[str]:
        return [s.strip() for s in self.seats_text.split(",") if s.strip()]

    @property
    def amount_halalas(self) -> int:
        """Moyasar works in the smallest unit of the currency: 1 SAR = 100 halalas."""
        return self.total * 100

    @property
    def hold_is_active(self) -> bool:
        return (self.status == self.Status.PENDING and self.hold_expires_at is not None
                and self.hold_expires_at > timezone.now())


class BookingSeat(models.Model):
    """A booked seat. The UniqueConstraint stops one seat being sold twice for the same showtime."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="seats")
    showtime = models.ForeignKey(Showtime, on_delete=models.CASCADE, related_name="booked_seats")
    seat = models.CharField(max_length=4)                    # e.g. "E7"
    seat_type = models.CharField(max_length=10)
    price = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["showtime", "seat"], name="one_booking_per_seat")]

    def __str__(self) -> str:
        return f"{self.seat} - {self.showtime}"


class BookingItem(models.Model):
    """Food or a drink ordered with the booking (collected at the snack counter with the e-ticket)."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey("food.MenuItem", on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=80)                   # kept even if the menu item changes later
    size = models.CharField(max_length=10, blank=True)       # "Medium"
    quantity = models.PositiveSmallIntegerField()
    unit_price = models.PositiveIntegerField()

    def __str__(self) -> str:
        return f"{self.quantity} x {self.name} {self.size}".strip()

    @property
    def line_total(self) -> int:
        return self.quantity * self.unit_price


class Payment(models.Model):
    """One Moyasar payment (a booking can have several attempts: a declined card, then a good one).
    Every field is copied from Moyasar's API (fetched with the secret key), never from the browser."""

    class Status(models.TextChoices):
        INITIATED = "initiated", _("Initiated")
        PAID = "paid", _("Paid")
        FAILED = "failed", _("Failed")
        AUTHORIZED = "authorized", _("Authorized")
        CAPTURED = "captured", _("Captured")
        REFUNDED = "refunded", _("Refunded")
        VOIDED = "voided", _("Voided")
        VERIFIED = "verified", _("Verified")

    SUCCESS = (Status.PAID, Status.CAPTURED)        # the money was taken

    moyasar_id = models.CharField(max_length=64, unique=True)
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="payments")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.INITIATED)
    amount = models.PositiveIntegerField(default=0)                   # halalas (1 SAR = 100)
    currency = models.CharField(max_length=3, default="SAR")
    method = models.CharField(max_length=20, blank=True)              # creditcard, applepay, stcpay...
    card_company = models.CharField(max_length=20, blank=True)        # visa, mada, mastercard...
    card_last4 = models.CharField(max_length=4, blank=True)
    message = models.CharField(max_length=255, blank=True)            # the gateway's message, e.g. "Insufficient Funds"
    live = models.BooleanField(default=False)                         # False: test (sandbox) payment
    # True for the one payment that paid the booking. The UniqueConstraint makes a second one impossible.
    is_booking_payment = models.BooleanField(default=False)
    refund_reason = models.CharField(max_length=255, blank=True)
    needs_attention = models.BooleanField(default=False, help_text=_("Money was taken but could not be matched or "
                                                                  "refunded automatically: check it in Moyasar."))
    verified_at = models.DateTimeField(null=True, blank=True)         # the last time it was fetched from Moyasar
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["booking"], condition=Q(is_booking_payment=True),
                                               name="one_paying_payment_per_booking")]

    def __str__(self) -> str:
        return f"{self.moyasar_id} ({self.status}, {self.amount / 100:.2f} {self.currency})"

    @property
    def amount_sar(self) -> float:
        return self.amount / 100

    @property
    def is_success(self) -> bool:
        return self.status in self.SUCCESS


class Ticket(models.Model):
    """One ticket per seat, made only after the payment was verified. The QR code holds the ticket code signed with
    the site's SECRET_KEY (bookings/tickets.py), nothing about the customer or the payment."""

    class Status(models.TextChoices):
        VALID = "valid", _("Valid")
        USED = "used", _("Used")
        VOID = "void", _("Void")

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="tickets")
    showtime = models.ForeignKey(Showtime, on_delete=models.CASCADE, related_name="tickets")
    seat = models.CharField(max_length=4)
    seat_type = models.CharField(max_length=10)
    code = models.CharField(max_length=12, unique=True)               # e.g. "TK7F3A91C2E4", printed under the QR
    status = models.CharField(max_length=5, choices=Status.choices, default=Status.VALID)
    used_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name="checked_in_tickets")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["booking", "id"]
        constraints = [models.UniqueConstraint(fields=["booking", "seat"], name="one_ticket_per_booking_seat")]
        permissions = [("check_in_ticket", "Can check tickets at the hall entrance")]

    def __str__(self) -> str:
        return f"{self.code} - {self.seat} - {self.showtime}"


class EmailDelivery(models.Model):
    """Every try to email a booking confirmation (sent or not), so a failed email can be found and sent again."""

    class Status(models.TextChoices):
        SENT = "sent", _("Sent")
        FAILED = "failed", _("Failed")

    class Kind(models.TextChoices):
        TICKETS = "tickets", _("Booking confirmed (e-tickets)")
        CANCELLED = "cancelled", _("Booking cancelled")

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="email_deliveries")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TICKETS)
    provider = models.CharField(max_length=10)                        # "smtp" (Gmail), "mailjet" or "console"
    recipient = models.EmailField()
    status = models.CharField(max_length=6, choices=Status.choices)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "email deliveries"

    def __str__(self) -> str:
        return f"{self.booking.code} -> {self.recipient} ({self.status})"


class WebhookEvent(models.Model):
    """Every Moyasar webhook received. Moyasar may send the same event again: the unique event_id makes sure
    it is handled once."""

    event_id = models.CharField(max_length=64, unique=True)
    type = models.CharField(max_length=40)
    payment_id = models.CharField(max_length=64, blank=True)
    live = models.BooleanField(default=False)
    result = models.CharField(max_length=255, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self) -> str:
        return f"{self.type} {self.payment_id}"
