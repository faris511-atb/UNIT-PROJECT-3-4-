"""python manage.py reconcile_payments

Safety net (run it every few minutes with cron / Task Scheduler in production):
1. Frees the seats of checkouts whose hold has ended.
2. Checks with Moyasar every payment that is still "initiated" (for example the customer closed the page during
   3-D Secure and the webhook was missed). A payment that turns out paid confirms its booking and emails it.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings import checkout, moyasar
from bookings.emails import send_ticket_email
from bookings.models import Payment


class Command(BaseCommand):
    help = "Release expired seat holds and re-check unfinished Moyasar payments."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=2, help="Check payments started in the last N days (default 2).")

    def handle(self, *args, **options):
        released = checkout.release_expired_holds()
        self.stdout.write(f"Expired holds released: {released}")
        if not moyasar.is_configured():
            self.stdout.write(self.style.WARNING("Moyasar keys are not set: payments were not checked."))
            return
        since = timezone.now() - timedelta(days=options["days"])
        open_payments = Payment.objects.filter(status__in=[Payment.Status.INITIATED, Payment.Status.AUTHORIZED],
                                               created_at__gte=since)
        for payment in open_payments:
            try:
                outcome = checkout.fetch_and_apply(payment.moyasar_id, source="reconcile")
            except moyasar.MoyasarError as error:
                self.stdout.write(self.style.ERROR(f"{payment.moyasar_id}: {error}"))
                continue
            if outcome.newly_confirmed:
                send_ticket_email(outcome.booking)
            self.stdout.write(f"{payment.moyasar_id} ({payment.booking.code}): {outcome.result}")
        attention = Payment.objects.filter(needs_attention=True).count()
        if attention:
            self.stdout.write(self.style.WARNING(f"{attention} payment(s) need attention: see Admin > Payments."))
