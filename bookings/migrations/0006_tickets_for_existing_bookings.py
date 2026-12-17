"""Bookings made before the payment gateway had one QR code for the whole booking. Give every confirmed online
booking one ticket per seat, so their e-tickets keep working with the new per-seat QR codes."""

import secrets

from django.db import migrations


def make_tickets(apps, schema_editor):
    Booking = apps.get_model("bookings", "Booking")
    Ticket = apps.get_model("bookings", "Ticket")
    used = set(Ticket.objects.values_list("code", flat=True))
    for booking in Booking.objects.filter(status="confirmed", is_box_office=False).prefetch_related("seats"):
        for seat in booking.seats.all():
            code = "TK" + secrets.token_hex(5).upper()
            while code in used:
                code = "TK" + secrets.token_hex(5).upper()
            used.add(code)
            Ticket.objects.get_or_create(booking=booking, seat=seat.seat, defaults={
                "showtime_id": booking.showtime_id, "seat_type": seat.seat_type, "code": code})
        if booking.paid_at is None:
            booking.paid_at = booking.created_at
            booking.save(update_fields=["paid_at"])


class Migration(migrations.Migration):
    dependencies = [("bookings", "0005_payments_and_tickets")]
    operations = [migrations.RunPython(make_tickets, migrations.RunPython.noop)]
