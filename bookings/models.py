from django.conf import settings
from django.db import models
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
    """A booking: CONFIRMED when it is made, and CANCELLED if its owner cancels it (the seats are freed)."""

    class Status(models.TextChoices):
        CONFIRMED = "confirmed", _("Confirmed")
        CANCELLED = "cancelled", _("Cancelled")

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
