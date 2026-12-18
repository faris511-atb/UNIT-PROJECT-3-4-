"""python manage.py send_pending_tickets

Emails the confirmation to every confirmed booking whose email failed (for example Gmail could not be reached).
Only bookings for shows that have not started yet."""

from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings.emails import send_ticket_email
from bookings.models import Booking


class Command(BaseCommand):
    help = "Send the booking confirmation emails that could not be sent before."

    def handle(self, *args, **options):
        waiting = Booking.objects.filter(status=Booking.Status.CONFIRMED, is_box_office=False,
                                         ticket_emailed_at__isnull=True, showtime__starts_at__gt=timezone.now(),
                                         paid_at__isnull=False)
        sent = failed = 0
        for booking in waiting:
            if send_ticket_email(booking):
                sent += 1
            else:
                failed += 1
        self.stdout.write(f"Sent: {sent}. Still failing: {failed}.")
