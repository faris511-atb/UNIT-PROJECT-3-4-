"""Add the cinemas in Riyadh, their halls, and showtimes for the next 7 days (with some seats already sold):

    python manage.py seed_cinemas

Run it again any day: it only adds the showtimes that are missing, so there are always 7 days to book.
Add --reset to delete all the cinemas, showtimes and bookings first.
"""

import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings.layouts import EXPERIENCES, seat_price, seat_type, split_label
from bookings.models import Booking, BookingSeat, Cinema, Hall, Showtime
from movies.models import Movie

DAYS = 7

CINEMAS = [
    {"name": "ClassicCinema U Walk", "area": "U Walk", "district": "Riyadh",
     "description": "An open-air walk of cafes and restaurants, with our cinema at its heart.",
     "halls": [("Hall 1", "standard"), ("Hall 2", "standard"), ("Hall 3", "suites")]},
    {"name": "ClassicCinema Riyadh Park", "area": "Riyadh Park", "district": "Riyadh",
     "description": "Our biggest cinema, with every experience under one roof.",
     "halls": [("Hall 1", "standard"), ("Hall 2", "imax"), ("Hall 3", "suites")]},
    {"name": "ClassicCinema Al Nakheel Mall", "area": "Al Nakheel Mall", "district": "Riyadh",
     "description": "A family favourite with big halls and an IMAX screen.",
     "halls": [("Hall 1", "standard"), ("Hall 2", "standard"), ("Hall 3", "imax")]},
    {"name": "ClassicCinema Riyadh Front", "area": "Riyadh Front", "district": "Riyadh",
     "description": "A modern cinema next to the shops and restaurants of Riyadh Front.",
     "halls": [("Hall 1", "standard"), ("Hall 2", "imax"), ("Hall 3", "suites")]},
]

# The times of the showings in each kind of hall
SLOTS = {
    "standard": ["14:00", "16:45", "19:30", "22:15"],
    "imax": ["15:30", "19:00", "22:30"],
    "suites": ["17:00", "20:30", "23:30"],
}
FEATURED = "Interstellar"     # always has a showing in every experience, every day (it has a trailer for the 3D hall)


class Command(BaseCommand):
    help = "Add cinemas, halls and showtimes for the next 7 days (--reset deletes them first)"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete all cinemas, showtimes and bookings first")
        parser.add_argument("--sample-sales", action="store_true",
                            help="Also mark some seats as sold at the box office (fake sales, to try the dashboard). "
                                 "Without it the halls start empty and the dashboard shows only real bookings.")

    def handle(self, *args, **options):
        if options["reset"]:
            Cinema.objects.all().delete()       # CASCADE: halls, showtimes, bookings and their seats
            self.stdout.write("All cinemas, showtimes and bookings deleted.")

        movies = list(Movie.objects.order_by("id"))
        if not movies:
            self.stdout.write("Add movies first:  python manage.py seed_movies")
            return
        featured = next((m for m in movies if m.title == FEATURED), None)

        halls = []
        for data in CINEMAS:
            cinema, _ = Cinema.objects.get_or_create(
                name=data["name"], defaults={"area": data["area"], "district": data["district"], "description": data["description"]})
            for hall_name, experience in data["halls"]:
                hall, _ = Hall.objects.get_or_create(cinema=cinema, name=hall_name, defaults={"experience": experience})
                halls.append(hall)

        today = timezone.localdate()
        now = timezone.now()
        added = 0
        for day_offset in range(DAYS):
            day = today + timedelta(days=day_offset)
            turn = day.toordinal()                      # changes the movies of each hall from day to day
            featured_done = set()
            for hall_index, hall in enumerate(halls):
                for slot_index, slot in enumerate(SLOTS[hall.experience]):
                    starts = timezone.make_aware(datetime.combine(day, time.fromisoformat(slot)))
                    if starts <= now or Showtime.objects.filter(hall=hall, starts_at=starts).exists():
                        continue
                    movie = movies[(turn + hall_index * 3 + slot_index) % len(movies)]
                    # Interstellar: one showing in each experience every day
                    if featured and hall.experience not in featured_done and slot_index == 1:
                        movie = featured
                        featured_done.add(hall.experience)
                    showtime = Showtime.objects.create(movie=movie, hall=hall, starts_at=starts)
                    if options["sample_sales"]:
                        self.sell_some_seats(showtime, day_offset)
                    added += 1

        self.stdout.write(self.style.SUCCESS(
            f"Done: {Cinema.objects.count()} cinemas, {Hall.objects.count()} halls, {added} showtimes added "
            f"({Showtime.objects.filter(starts_at__gt=now).count()} upcoming)."))

    def sell_some_seats(self, showtime, day_offset: int) -> None:
        """Mark some seats as already sold (more for sooner days), mostly in the middle like real halls."""
        experience = showtime.hall.experience
        config = EXPERIENCES[experience]
        per_row = sum(config["blocks"])
        rng = random.Random(showtime.id * 7919)
        share = rng.uniform(0.18, 0.5) - day_offset * 0.035
        labels = []
        for r, row in enumerate(config["rows"]):
            for n in range(1, per_row + 1):
                center = 1 - abs((n - (per_row + 1) / 2) / per_row) * 1.4       # middle seats are wanted more
                depth = 1 - abs(r - len(config["rows"]) * 0.6) / len(config["rows"])
                if rng.random() < max(0.02, share * (0.55 + center * 0.6 + depth * 0.4)):
                    labels.append(f"{row}{n}")
        if not labels:
            return
        booking = Booking.objects.create(
            code="BX" + f"{showtime.id:08d}", showtime=showtime, full_name="Box Office", phone="", email="boxoffice@classiccinema.sa",
            seats_text=", ".join(labels)[:300], total=sum(seat_price(experience, label) for label in labels), is_box_office=True)
        booking.tickets_total = booking.total
        booking.save(update_fields=["tickets_total"])
        BookingSeat.objects.bulk_create([
            BookingSeat(booking=booking, showtime=showtime, seat=label,
                        seat_type=seat_type(experience, split_label(label)[0]), price=seat_price(experience, label))
            for label in labels])
