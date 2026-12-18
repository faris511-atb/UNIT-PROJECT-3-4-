"""python manage.py remove_sample_sales

Deletes the fake box office sales made by `seed_cinemas --sample-sales` (older versions made them always): their seats
become free, and the dashboard shows only the real online bookings. Online bookings are never touched.
"""

from django.core.management.base import BaseCommand

from bookings.models import Booking


class Command(BaseCommand):
    help = "Delete the sample box office sales (their seats become free). Real online bookings are kept."

    def handle(self, *args, **options):
        sample = Booking.objects.filter(is_box_office=True)
        count = sample.count()
        sample.delete()                                   # CASCADE: their BookingSeat rows, so the seats are free
        self.stdout.write(self.style.SUCCESS(f"{count} sample box office bookings deleted. "
                                             f"{Booking.objects.count()} real bookings kept."))
