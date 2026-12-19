"""Tests of the Moyasar payment, the seat holds, the QR tickets and the confirmation email (Gmail SMTP).

Moyasar's API is replaced by FakeMoyasar (no network): it keeps payments the way Moyasar's
GET /v1/payments/<id> returns them, so the tests decide what the "bank" says."""

import copy
import json
import re
import uuid
from django.test import RequestFactory
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from bookings import checkout, moyasar, tickets as ticket_codes
from bookings.models import Booking, BookingSeat, EmailDelivery, Payment, Ticket, WebhookEvent
from main.testing import SiteTestCase

CUSTOMER = {"full_name": "Sara Alharbi", "phone": "0551234567", "email": "sara.checkout@example.com"}
PAYMENT_SETTINGS = dict(MOYASAR_PUBLISHABLE_KEY="pk_test_public123", MOYASAR_SECRET_KEY="sk_test_SECRET987",
                        MOYASAR_WEBHOOK_SECRET="whsec-long-random-value", SITE_URL="http://testserver")


class FakeMoyasar:
    """Plays Moyasar's API."""

    def __init__(self):
        self.payments = {}
        self.refunded = []

    def add(self, booking, status="paid", amount=None, currency="SAR", message="APPROVED", code=None) -> str:
        payment_id = str(uuid.uuid4())
        self.payments[payment_id] = {
            "id": payment_id, "status": status, "amount": booking.amount_halalas if amount is None else amount,
            "currency": currency, "description": f"ClassicCinema booking {booking.code}",
            "metadata": {"booking_code": code or booking.code},
            "source": {"type": "creditcard", "company": "visa", "name": "Sara",
                       "number": "4111-11XX-XXXX-1111", "message": message},
        }
        return payment_id

    def fetch(self, payment_id):
        if payment_id not in self.payments:
            raise moyasar.MoyasarError("Moyasar answered 404: Object not found", 404)
        return copy.deepcopy(self.payments[payment_id])

    def refund(self, payment_id, amount=None):
        self.refunded.append(payment_id)
        self.payments[payment_id]["status"] = "refunded"
        return copy.deepcopy(self.payments[payment_id])


@override_settings(**PAYMENT_SETTINGS)
class PaymentTestCase(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.bank = FakeMoyasar()
        for name, fake in (("fetch_payment", self.bank.fetch), ("refund_payment", self.bank.refund)):
            patcher = mock.patch.object(moyasar, name, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.movie = self.make_movie()
        self.show = self.make_showtime(self.movie)
        self.user = self.make_user("sara", email="sara.account@example.com")

    # ------------------------------------------------------------ steps
    def checkout_as(self, client, seats=("E7", "E8")):
        """Steps 2-4: choose seats, give the details (this holds the seats). Returns the PENDING booking."""
        client.post(reverse("bookings:seats", args=[self.show.id]), {"seat": list(seats)})
        client.post(reverse("bookings:details"), CUSTOMER)
        return Booking.objects.filter(status=Booking.Status.PENDING).order_by("-id").first()

    def start_checkout(self, seats=("E7", "E8")):
        self.client.force_login(self.user)
        return self.checkout_as(self.client, seats)

    def come_back(self, booking, payment_id, client=None, status_in_url="paid"):
        """Moyasar sends the customer back to the callback URL."""
        url = reverse("bookings:payment_return", args=[booking.code])
        return (client or self.client).get(url, {"id": payment_id, "status": status_in_url, "message": "x"})

    def webhook(self, payment_id, event_type="payment_paid", secret="whsec-long-random-value", event_id=None):
        body = {"id": event_id or str(uuid.uuid4()), "type": event_type, "created_at": "2026-12-13T10:00:00Z",
                "secret_token": secret, "account_name": "ClassicCinema", "live": False,
                "data": self.bank.payments.get(payment_id, {"id": payment_id})}
        return self.client.post(reverse("bookings:moyasar_webhook"), json.dumps(body), content_type="application/json")


class SuccessfulPaymentTests(PaymentTestCase):
    def test_details_step_holds_the_seats_before_payment(self):
        booking = self.start_checkout()
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertTrue(booking.hold_is_active)
        self.assertEqual(set(BookingSeat.objects.filter(booking=booking).values_list("seat", flat=True)), {"E7", "E8"})
        self.assertFalse(Ticket.objects.exists())                        # no ticket before the payment

    def test_payment_page_shows_moyasar_with_public_key_only(self):
        booking = self.start_checkout()
        response = self.client.get(reverse("bookings:payment"))
        html = response.content.decode()
        self.assertContains(response, "cdn.moyasar.com/mpf/")
        self.assertContains(response, "pk_test_public123")
        self.assertNotIn("sk_test_SECRET987", html)                     # the secret key never reaches the browser
        self.assertNotIn("whsec-long-random-value", html)
        data = response.context["moyasar_data"]["config"]
        self.assertEqual(data["amount"], booking.total * 100)          # halalas
        self.assertEqual(data["currency"], "SAR")
        self.assertEqual(data["metadata"], {"booking_code": booking.code})
        self.assertTrue(data["callback_url"].endswith(reverse("bookings:payment_return", args=[booking.code])))

    def test_successful_payment_confirms_issues_tickets_and_emails(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking)
        response = self.come_back(booking, payment_id)
        self.assertRedirects(response, reverse("bookings:ticket", args=[booking.code]))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertIsNotNone(booking.paid_at)
        self.assertEqual(booking.card_last4, "1111")
        payment = Payment.objects.get(moyasar_id=payment_id)
        self.assertTrue(payment.is_booking_payment)
        self.assertEqual((payment.status, payment.amount, payment.card_company), ("paid", booking.total * 100, "visa"))
        self.assertEqual(sorted(booking.tickets.values_list("seat", flat=True)), ["E7", "E8"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["sara.checkout@example.com"])   # the email given at checkout
        self.assertNotIn("booking", self.client.session)                 # the cart is emptied
        page = self.client.get(reverse("bookings:ticket", args=[booking.code]))
        self.assertContains(page, "Booking confirmed")
        self.assertContains(page, "PAID")
        self.assertEqual(page.content.decode().count('class="ticket-qr"'), 2)   # one QR per seat

    def test_callback_address_gives_no_access_to_someone_else(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking)
        stranger = self.client_class()
        self.come_back(booking, payment_id, client=stranger)          # the address leaked (history, screenshot)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)    # confirming is safe: Moyasar said paid
        url = reverse("bookings:ticket", args=[booking.code])
        self.assertRedirects(stranger.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_webhook_alone_confirms_when_the_customer_never_comes_back(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking)
        response = self.webhook(payment_id)
        self.assertEqual(response.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.tickets.count(), 2)
        self.assertEqual(len(mail.outbox), 1)

    def test_reconcile_command_confirms_a_saved_payment(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking, status="initiated")
        self.client.post(reverse("bookings:payment_save", args=[booking.code]), json.dumps({"id": payment_id}),
                         content_type="application/json")
        self.assertEqual(Payment.objects.get().status, "initiated")
        self.bank.payments[payment_id]["status"] = "paid"               # 3-D Secure finished, browser closed
        call_command("reconcile_payments", stdout=mock.MagicMock())
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(len(mail.outbox), 1)


class FailedPaymentTests(PaymentTestCase):
    def test_redirect_saying_paid_is_not_trusted(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking, status="failed", message="Insufficient Funds")
        response = self.come_back(booking, payment_id, status_in_url="paid")     # a forged "paid" in the address
        self.assertRedirects(response, reverse("bookings:payment"), fetch_redirect_response=False)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertFalse(Ticket.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_unknown_payment_id_is_not_trusted(self):
        booking = self.start_checkout()
        response = self.come_back(booking, str(uuid.uuid4()))
        self.assertEqual(response.status_code, 202)                    # "confirming..." page, nothing confirmed
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_declined_card_keeps_the_hold_and_can_try_again(self):
        booking = self.start_checkout()
        declined = self.bank.add(booking, status="failed", message="Declined")
        response = self.come_back(booking, declined, status_in_url="failed")
        self.assertRedirects(response, reverse("bookings:payment"), fetch_redirect_response=False)
        page = self.client.get(reverse("bookings:payment"))
        self.assertContains(page, "Payment declined: Declined")
        self.assertEqual(BookingSeat.objects.filter(booking=booking).count(), 2)   # still held
        # A second card works
        good = self.bank.add(booking)
        self.come_back(booking, good)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(Payment.objects.get(moyasar_id=declined).status, "failed")
        self.assertTrue(Payment.objects.get(moyasar_id=good).is_booking_payment)

    def test_abandoned_3ds_comes_back_without_payment(self):
        booking = self.start_checkout()
        initiated = self.bank.add(booking, status="initiated")
        response = self.come_back(booking, initiated, status_in_url="failed")
        self.assertRedirects(response, reverse("bookings:payment"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("bookings:payment")), "not completed")
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_cancel_payment_releases_the_seats(self):
        booking = self.start_checkout()
        response = self.client.post(reverse("bookings:payment_cancel", args=[booking.code]))
        self.assertRedirects(response, reverse("bookings:seats", args=[self.show.id]), fetch_redirect_response=False)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.UNPAID)
        self.assertFalse(BookingSeat.objects.exists())
        # Another customer can now buy them
        other = self.client_class()
        other.force_login(self.make_user("omar"))
        self.assertIsNotNone(self.checkout_as(other))

    def test_wrong_amount_is_refused_and_refunded(self):
        booking = self.start_checkout()
        cheap = self.bank.add(booking, amount=100)                     # amount edited in the browser: 1 SAR
        self.come_back(booking, cheap)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertIn(cheap, self.bank.refunded)
        self.assertFalse(Ticket.objects.exists())

    def test_wrong_currency_is_refused(self):
        booking = self.start_checkout()
        usd = self.bank.add(booking, currency="USD")
        self.come_back(booking, usd)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_payment_of_another_booking_is_refused(self):
        booking = self.start_checkout()
        other_user = self.make_user("omar")
        other_booking = Booking.objects.create(code="CCOTHER001", showtime=self.show, user=other_user, full_name="Omar",
                                               phone="0550000000", email="o@example.com", seats_text="A1",
                                               total=booking.total, status=Booking.Status.PENDING)
        theirs = self.bank.add(other_booking)
        self.come_back(booking, theirs)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)


class DuplicateTests(PaymentTestCase):
    def test_callback_and_webhook_confirm_once(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking)
        self.come_back(booking, payment_id)
        self.come_back(booking, payment_id)                            # refresh of the callback page
        event = str(uuid.uuid4())
        self.webhook(payment_id, event_id=event)
        self.webhook(payment_id, event_id=event)                       # Moyasar retries the same event
        self.assertEqual(Ticket.objects.count(), 2)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)                          # one email
        self.assertEqual(WebhookEvent.objects.count(), 1)

    def test_second_payment_for_a_paid_booking_is_refunded(self):
        booking = self.start_checkout()
        first, second = self.bank.add(booking), self.bank.add(booking)
        self.come_back(booking, first)
        self.come_back(booking, second)
        self.assertEqual(self.bank.refunded, [second])
        self.assertEqual(Payment.objects.get(moyasar_id=second).status, "refunded")
        self.assertEqual(Payment.objects.filter(is_booking_payment=True).count(), 1)
        self.assertEqual(Ticket.objects.count(), 2)

    def test_paid_booking_cannot_start_another_payment(self):
        booking = self.start_checkout()
        self.come_back(booking, self.bank.add(booking))
        response = self.client.post(reverse("bookings:payment_prepare", args=[booking.code]))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["redirect"], reverse("bookings:ticket", args=[booking.code]))

    def test_prepare_renews_the_hold(self):
        booking = self.start_checkout()
        Booking.objects.filter(pk=booking.pk).update(hold_expires_at=timezone.now() + timedelta(seconds=20))
        response = self.client.post(reverse("bookings:payment_prepare", args=[booking.code]))
        self.assertEqual(response.status_code, 200)
        booking.refresh_from_db()
        self.assertGreater(booking.hold_expires_at, timezone.now() + timedelta(minutes=10))

    def test_two_customers_cannot_hold_the_same_seat(self):
        other = self.client_class()
        other.force_login(self.make_user("omar"))
        other.post(reverse("bookings:seats", args=[self.show.id]), {"seat": ["E7"]})   # Omar picks E7 first...
        self.start_checkout(("E7",))                                                    # ...but Sara holds it first
        response = other.post(reverse("bookings:details"), CUSTOMER)
        self.assertRedirects(response, reverse("bookings:seats", args=[self.show.id]), fetch_redirect_response=False)
        self.assertEqual(Booking.objects.filter(status=Booking.Status.PENDING).count(), 1)
        # And the seat map shows E7 as taken to everyone else
        page = other.post(reverse("bookings:seats", args=[self.show.id]), {"seat": ["E7"]})
        self.assertContains(page, "was just booked")

    def test_expired_hold_frees_the_seat(self):
        booking = self.start_checkout(("E7",))
        Booking.objects.filter(pk=booking.pk).update(hold_expires_at=timezone.now() - timedelta(minutes=1))
        other = self.client_class()
        other.force_login(self.make_user("omar"))
        self.assertIsNotNone(self.checkout_as(other, ("E7",)))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.UNPAID)

    def test_late_payment_after_seat_was_resold_is_refunded(self):
        booking = self.start_checkout(("E7",))
        payment_id = self.bank.add(booking, status="initiated")
        Booking.objects.filter(pk=booking.pk).update(hold_expires_at=timezone.now() - timedelta(minutes=1))
        other = self.client_class()
        other.force_login(self.make_user("omar"))
        self.checkout_as(other, ("E7",))                               # Omar holds E7 after Sara's hold ended
        self.bank.payments[payment_id]["status"] = "paid"
        response = self.come_back(booking, payment_id)
        self.assertRedirects(response, reverse("bookings:seats", args=[self.show.id]), fetch_redirect_response=False)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.UNPAID)
        self.assertIn(payment_id, self.bank.refunded)
        self.assertFalse(booking.tickets.exists())

    def test_late_payment_takes_the_seats_again_if_free(self):
        booking = self.start_checkout(("E7",))
        payment_id = self.bank.add(booking)
        Booking.objects.filter(pk=booking.pk).update(hold_expires_at=timezone.now() - timedelta(minutes=1))
        checkout.release_expired_holds()
        self.come_back(booking, payment_id)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertTrue(BookingSeat.objects.filter(booking=booking, seat="E7").exists())

    def test_changing_the_seats_releases_the_old_hold(self):
        booking = self.start_checkout(("E7",))
        self.client.post(reverse("bookings:seats", args=[self.show.id]), {"seat": ["E9"]})
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.UNPAID)
        self.assertFalse(BookingSeat.objects.filter(seat="E7").exists())


class WebhookSecurityTests(PaymentTestCase):
    def test_wrong_secret_is_refused(self):
        booking = self.start_checkout()
        payment_id = self.bank.add(booking)
        self.assertEqual(self.webhook(payment_id, secret="guess").status_code, 403)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_webhook_data_is_checked_with_the_api(self):
        """A webhook with a valid secret but fake data ("paid") is still checked with Moyasar's API."""
        booking = self.start_checkout()
        payment_id = self.bank.add(booking, status="failed")
        body = {"id": "evt1", "type": "payment_paid", "secret_token": "whsec-long-random-value", "live": False,
                "data": {**self.bank.payments[payment_id], "status": "paid"}}
        self.client.post(reverse("bookings:moyasar_webhook"), json.dumps(body), content_type="application/json")
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    @override_settings(MOYASAR_WEBHOOK_SECRET="")
    def test_webhook_is_off_without_a_secret(self):
        self.assertEqual(self.webhook(str(uuid.uuid4()), secret="").status_code, 503)


class TicketQRTests(PaymentTestCase):
    def confirmed(self, seats=("E7", "E8")):
        booking = self.start_checkout(seats)
        self.come_back(booking, self.bank.add(booking))
        booking.refresh_from_db()
        return booking

    def test_qr_holds_a_signed_code_and_nothing_private(self):
        booking = self.confirmed()
        for ticket in booking.tickets.all():
            url = ticket_codes.check_url(ticket)
            self.assertIn(ticket.code, url)
            for private in (booking.email, booking.phone, booking.full_name.split()[0], booking.card_last4):
                self.assertNotIn(private, url)
            self.assertEqual(ticket_codes.find_ticket(url), ticket)

    def test_forged_qr_is_refused(self):
        ticket = self.confirmed().tickets.first()
        forged = ticket.code + ":AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        self.assertIsNone(ticket_codes.find_ticket(forged))
        self.assertIsNone(ticket_codes.find_ticket(ticket.code))       # a plain code only works when typed by staff
        self.assertEqual(self.client.get(reverse("bookings:check_ticket", args=[forged])).status_code, 403)

    def test_staff_admit_a_ticket_once(self):
        booking = self.confirmed()
        self.show.starts_at = timezone.now() + timedelta(minutes=30)
        self.show.save()
        ticket = booking.tickets.first()
        url = reverse("bookings:check_ticket", args=[ticket_codes.signed_value(ticket)])
        self.assertEqual(self.client.get(url).status_code, 403)       # customers can't check tickets
        door = self.client_class()
        door.force_login(self.make_user("door", group="Ticket checkers"))
        self.assertContains(door.get(url), "Valid ticket")
        self.assertContains(door.post(url), "Admitted")
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.USED)
        again = door.post(url)
        self.assertContains(again, "Do not admit")
        self.assertContains(again, "Already used")
        # The other seat's ticket still works
        other = booking.tickets.exclude(pk=ticket.pk).get()
        self.assertTrue(ticket_codes.admit(other, None)[0])

    def test_typed_ticket_code_finds_the_ticket(self):
        ticket = self.confirmed().tickets.first()
        door = self.client_class()
        door.force_login(self.make_user("door", group="Ticket checkers"))
        response = door.post(reverse("bookings:check_ticket_entry"), {"code": ticket.code.lower()})
        self.assertRedirects(response, reverse("bookings:check_ticket", args=[ticket_codes.signed_value(ticket)]))

    def test_too_early_and_cancelled_tickets_are_refused(self):
        booking = self.confirmed()
        ticket = booking.tickets.first()
        ok, text = ticket_codes.admit(ticket, None)                    # the show is in 48 hours
        self.assertFalse(ok)
        self.assertIn("Too early", text)
        self.assertEqual(ticket_codes.entry_status(ticket)[0], "early")
        self.client.post(reverse("bookings:cancel", args=[booking.code]))
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.VOID)
        self.show.starts_at = timezone.now() + timedelta(minutes=30)
        self.show.save()
        self.assertFalse(ticket_codes.admit(ticket, None)[0])

    def test_cancel_refunds_the_payment(self):
        booking = self.confirmed()
        payment = Payment.objects.get(is_booking_payment=True)
        self.client.post(reverse("bookings:cancel", args=[booking.code]))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.bank.refunded, [payment.moyasar_id])
        self.assertFalse(BookingSeat.objects.filter(booking=booking).exists())


@override_settings(EMAIL_LOG_TO_CONSOLE=False, DEFAULT_FROM_EMAIL="ClassicCinema <ukraine.samal@gmail.com>")
class EmailTests(PaymentTestCase):
    """The confirmation goes through Django's email (Gmail SMTP in .env; the tests keep it in mail.outbox)."""

    def pay(self, seats=("E7", "E8")):
        booking = self.start_checkout(seats)
        self.come_back(booking, self.bank.add(booking))
        booking.refresh_from_db()
        return booking

    def test_confirmation_is_sent_by_the_server_with_the_pictures_inside(self):
        booking = self.pay()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["sara.checkout@example.com"])
        self.assertEqual(message.from_email, "ClassicCinema <ukraine.samal@gmail.com>")
        self.assertIn(booking.code, message.subject)
        html = message.alternatives[0][0]
        for text in ("Dear Sara", self.movie.title, "Seat E7", "Seat E8", booking.code, f"{booking.total} SAR", "PAID",
                     "ClassicCinema Test", "Hall standard", 'src="cid:header"', 'src="cid:logo"',
                     'src="cid:qr0"', 'src="cid:qr1"'):
            self.assertIn(text, html)
        self.assertFalse(re.findall(r'src="https?://', html))            # nothing loaded from the internet
        images = {part["Content-ID"] for part in message.attachments if hasattr(part, "get")}
        self.assertLessEqual({"<qr0>", "<qr1>", "<logo>", "<header>"}, images)
        self.assertNotIn("1111", html)                                    # no card details in the email
        delivery = EmailDelivery.objects.get()
        self.assertEqual((delivery.status, delivery.provider), ("sent", "smtp"))
        self.assertIsNotNone(booking.ticket_emailed_at)

    def test_nothing_private_in_the_qr_codes(self):
        booking = self.pay(("A1",))
        for ticket in booking.tickets.all():
            url = ticket_codes.check_url(ticket)
            for private in (booking.email, booking.phone, "Sara"):
                self.assertNotIn(private, url)

    def test_a_wrong_gmail_password_keeps_the_booking_and_it_can_be_sent_later(self):
        import smtplib
        with mock.patch("django.core.mail.EmailMultiAlternatives.send",
                        side_effect=smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")):
            booking = self.pay()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)    # the paid booking is kept
        self.assertIsNone(booking.ticket_emailed_at)
        self.assertEqual(EmailDelivery.objects.get().status, "failed")
        self.assertContains(self.client.get(reverse("bookings:ticket", args=[booking.code])), "Send now")
        call_command("send_pending_tickets", stdout=mock.MagicMock())
        booking.refresh_from_db()
        self.assertIsNotNone(booking.ticket_emailed_at)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_short_network_problem_is_tried_again(self):
        sent = []

        def flaky(message):
            sent.append(1)
            if len(sent) == 1:
                raise OSError("network")
            return 1

        with mock.patch("django.core.mail.EmailMultiAlternatives.send", flaky), mock.patch("bookings.emails.time.sleep"):
            booking = self.pay()
        self.assertEqual(len(sent), 2)
        self.assertIsNotNone(booking.ticket_emailed_at)

    def test_unpaid_booking_is_never_emailed(self):
        from bookings.emails import send_ticket_email
        booking = self.start_checkout()
        self.assertFalse(send_ticket_email(booking))
        self.assertEqual(len(mail.outbox), 0)

    def test_cancelling_emails_the_customer_with_the_refund(self):
        booking = self.pay(("A1", "A2"))
        mail.outbox.clear()
        self.client.post(reverse("bookings:cancel", args=[booking.code]))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["sara.checkout@example.com"])
        self.assertIn("Booking cancelled", message.subject)
        html = message.alternatives[0][0]
        for text in ("Booking Cancelled", "Dear Sara", self.movie.title, "A1", "A2", booking.code, "REFUNDED",
                     f"{booking.total} SAR", 'src="cid:logo"'):
            self.assertIn(text, html)
        self.assertNotIn("cid:qr", html)                                  # no tickets in a cancellation
        self.assertIn("Refunded:", message.body)
        delivery = EmailDelivery.objects.get(kind="cancelled")
        self.assertEqual(delivery.status, "sent")

    def test_a_failed_refund_is_explained_in_the_email(self):
        booking = self.pay(("A1",))
        mail.outbox.clear()
        with mock.patch("bookings.checkout.moyasar.refund_payment", side_effect=moyasar.MoyasarError("down", 500)):
            self.client.post(reverse("bookings:cancel", args=[booking.code]))
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("IN PROGRESS", html)
        self.assertIn("Our team has been notified", html)

    def test_a_failed_cancellation_email_keeps_the_cancel(self):
        import smtplib
        booking = self.pay(("A1",))
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=smtplib.SMTPException("down")), \
                mock.patch("bookings.emails.time.sleep"):
            self.client.post(reverse("bookings:cancel", args=[booking.code]))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(EmailDelivery.objects.get(kind="cancelled").status, "failed")

    def test_a_booking_made_in_arabic_gets_its_emails_in_arabic(self):
        self.client.cookies["language"] = "ar"
        booking = self.pay(("A1",))
        self.assertEqual(booking.language, "ar")
        message = mail.outbox[0]
        self.assertIn("تأكيد الحجز", message.subject)
        html = message.alternatives[0][0]
        self.assertIn('dir="rtl"', html)
        self.assertIn("عزيزي Sara", html)
        header = [p for p in message.attachments if hasattr(p, "get") and p["Content-ID"] == "<header>"][0]
        self.assertIn("header.jpeg", header.get_filename())

    @override_settings(SITE_URL="https://random-words.trycloudflare.com")
    def test_no_links_to_a_temporary_tunnel(self):
        self.pay(("A1",))
        self.assertNotIn("trycloudflare.com", mail.outbox[0].alternatives[0][0])


class MoyasarClientTests(SiteTestCase):
    @override_settings(MOYASAR_SECRET_KEY="sk_test_abc", MOYASAR_API_URL="https://api.moyasar.com/v1")
    def test_fetch_uses_the_secret_key_with_basic_auth(self):
        with mock.patch("bookings.moyasar.requests.request") as request:
            request.return_value.status_code = 200
            request.return_value.json.return_value = {"id": "x", "status": "paid"}
            moyasar.fetch_payment("0b8a8c2e-1111-4222-8333-444455556666")
        method, url = request.call_args.args
        self.assertEqual((method, url), ("GET", "https://api.moyasar.com/v1/payments/0b8a8c2e-1111-4222-8333-444455556666"))
        self.assertEqual(request.call_args.kwargs["auth"], ("sk_test_abc", ""))

    @override_settings(MOYASAR_SECRET_KEY="sk_test_abc")
    def test_bad_payment_ids_never_reach_the_api(self):
        with mock.patch("bookings.moyasar.requests.request") as request:
            for bad in ("../refund", "x", "a/b/c-d-e-f-g"):
                with self.assertRaises(moyasar.MoyasarError):
                    moyasar.fetch_payment(bad)
        request.assert_not_called()

    @override_settings(MOYASAR_PUBLISHABLE_KEY="pk_live_x", MOYASAR_SECRET_KEY="sk_test_y", MOYASAR_WEBHOOK_SECRET="s")
    def test_mixed_test_and_live_keys_are_an_error(self):
        from bookings.checks import payment_settings
        self.assertIn("bookings.E002", [problem.id for problem in payment_settings(None)])


class ScannerTests(PaymentTestCase):
    """The door staff's camera scanner: valid tickets are admitted automatically, everything else is refused."""

    def setUp(self):
        super().setUp()
        booking = self.start_checkout(("E7", "E8"))
        self.come_back(booking, self.bank.add(booking))
        self.ticket = booking.tickets.order_by("id").first()
        self.door = self.client_class()
        self.door.force_login(self.make_user("door", group="Ticket checkers"))

    def at(self, minutes_from_now):
        self.show.starts_at = timezone.now() + timedelta(minutes=minutes_from_now)
        self.show.save()

    def scan(self, code, client=None):
        return (client or self.door).post(reverse("bookings:ticket_scan"), json.dumps({"code": code}),
                                          content_type="application/json")

    def test_ticket_checkers_can_open_the_scanner_and_nothing_else(self):
        self.assertEqual(self.door.get(reverse("bookings:ticket_scanner")).status_code, 200)
        self.assertRedirects(self.door.get(reverse("bookings:reports")), reverse("bookings:ticket_scanner"),
                             fetch_redirect_response=False)                     # sent back to the scanner
        self.assertEqual(self.client.get(reverse("bookings:ticket_scanner")).status_code, 403)   # a customer
        self.assertEqual(self.scan(ticket_codes.check_url(self.ticket), client=self.client).status_code, 403)

    def test_valid_ticket_is_admitted_automatically_once(self):
        self.at(20)                                                    # the show starts in 20 minutes
        answer = self.scan(ticket_codes.check_url(self.ticket)).json()
        self.assertEqual((answer["ok"], answer["status"], answer["seat"]), (True, "admitted", "E7"))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.USED)
        again = self.scan(ticket_codes.check_url(self.ticket)).json()
        self.assertEqual((again["ok"], again["status"]), (False, "used"))

    @override_settings(CHECKIN_OPENS_MINUTES=60, CHECKIN_CLOSES_MINUTES=30)
    def test_outside_the_entry_time_is_refused(self):
        self.at(90)                                                    # 90 minutes early: entry opens at 60
        early = self.scan(ticket_codes.check_url(self.ticket)).json()
        self.assertEqual((early["ok"], early["status"]), (False, "early"))
        self.at(-45)                                                   # started 45 minutes ago: closed after 30
        late = self.scan(ticket_codes.check_url(self.ticket)).json()
        self.assertEqual((late["ok"], late["status"]), (False, "late"))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.VALID)      # still usable at the right time
        self.at(-10)
        self.assertTrue(self.scan(ticket_codes.check_url(self.ticket)).json()["ok"])

    def test_forged_and_plain_codes_are_refused(self):
        self.at(10)
        for code in (self.ticket.code, self.ticket.code + ":forged", "https://example.com/hello", ""):
            answer = self.scan(code).json()
            self.assertEqual((answer["ok"], answer["status"]), (False, "forged"))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.VALID)


class MaskedKeyTests(PaymentTestCase):
    @override_settings(MOYASAR_SECRET_KEY="sk_test_Q47Zr\u2022\u2022\u2022\u2022")
    def test_masked_secret_key_gives_a_clear_page_not_a_server_error(self):
        from bookings.checks import payment_settings
        self.assertIn("bookings.E004", [p.id for p in payment_settings(None)])
        mock.patch.stopall()                                              # use the real client
        booking = self.start_checkout()
        response = self.come_back(booking, str(uuid.uuid4()))
        self.assertEqual(response.status_code, 202)                       # "Confirming your payment...", no traceback


class ReturnAddressTests(PaymentTestCase):
    @override_settings(SITE_URL="https://old-dead-tunnel.trycloudflare.com",
                       ALLOWED_HOSTS=["testserver", "new-tunnel.trycloudflare.com"])
    def test_moyasar_sends_the_customer_back_to_the_address_in_use(self):
        from bookings.views import payment_urls
        booking = self.start_checkout(("A1",))
        request = self.client.get("/").wsgi_request
        self.assertEqual(payment_urls(booking, request)["callback"],
                         f"http://testserver/booking/pay/{booking.code}/return/")
        tunnel = RequestFactory().get("/", HTTP_HOST="new-tunnel.trycloudflare.com", HTTP_X_FORWARDED_PROTO="https")
        self.assertEqual(payment_urls(booking, tunnel)["callback"],
                         f"https://new-tunnel.trycloudflare.com/booking/pay/{booking.code}/return/")


class DashboardRealDataTests(PaymentTestCase):
    def test_dashboard_shows_real_online_bookings_and_live_payments(self):
        booking = self.start_checkout(("E7", "E8"))
        self.come_back(booking, self.bank.add(booking))
        Booking.objects.create(code="BX00000001", showtime=self.show, full_name="Box Office", phone="",
                               email="b@example.com", seats_text="A1", total=999, is_box_office=True)
        staff = self.client_class()
        staff.force_login(self.make_user("boss", perms=["bookings.view_booking"], is_staff=True))
        page = staff.get(reverse("bookings:reports"))
        booking.refresh_from_db()
        self.assertEqual(page.context["source"], "online")                     # real bookings by default
        self.assertEqual(page.context["totals"]["bookings"], 1)
        self.assertEqual(page.context["totals"]["revenue"], booking.total)     # the sample 999 is not counted
        live = page.context["live"]
        self.assertEqual((live["paid_count"], live["paid_total"], live["tickets"]), (1, booking.total, 2))
        self.assertContains(page, "Payments &amp; tickets")
        self.assertEqual(staff.get(reverse("bookings:reports") + "?source=all").context["totals"]["revenue"],
                         booking.total + 999)

    def test_empty_dashboard_explains_what_to_do(self):
        staff = self.client_class()
        staff.force_login(self.make_user("boss", perms=["bookings.view_booking"], is_staff=True))
        page = staff.get(reverse("bookings:reports"))
        self.assertContains(page, "No paid bookings yet")
        self.assertNotContains(page, "Box office (sample data)")               # no sample sales: no tabs


class DemoPasswordTests(PaymentTestCase):
    def test_demo_passwords_come_from_env(self):
        import os
        from django.core.management.base import CommandError
        with mock.patch.dict(os.environ, {"DEMO_USERS_PASSWORD": "", "DEMO_ADMIN_PASSWORD": ""}):
            with self.assertRaises(CommandError):
                call_command("create_demo_users", stdout=mock.MagicMock())
        with mock.patch.dict(os.environ, {"DEMO_USERS_PASSWORD": "Team-Secret-7731", "DEMO_ADMIN_PASSWORD": "Boss-Secret-9902"}):
            out = mock.MagicMock()
            call_command("create_demo_users", stdout=out)
        from django.contrib.auth import authenticate
        self.assertIsNotNone(authenticate(username="customer", password="Team-Secret-7731"))
        self.assertIsNotNone(authenticate(username="admin", password="Boss-Secret-9902"))
        self.assertIsNone(authenticate(username="admin", password="Team-Secret-7731"))
        printed = " ".join(str(c) for c in out.write.call_args_list)
        self.assertNotIn("Secret", printed)                                      # never printed


class ScannerOnlyTests(PaymentTestCase):
    def test_door_staff_only_see_the_scanner(self):
        door = self.client_class()
        door.force_login(self.make_user("door1", group="Ticket checkers"))
        scanner = reverse("bookings:ticket_scanner")
        for page in (reverse("main:home"), reverse("accounts:profile"), reverse("movies:all"),
                     reverse("bookings:my_bookings"), "/admin/", "/no-such-page/"):
            self.assertRedirects(door.get(page), scanner, fetch_redirect_response=False)
        page = door.get(scanner)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Type a code")
        self.assertNotContains(page, reverse("movies:all"))                    # no links to the rest of the site
        self.assertNotContains(page, "My bookings")
        self.assertEqual(door.get(reverse("bookings:check_ticket_entry")).status_code, 200)
        self.assertEqual(door.post(reverse("accounts:logout")).status_code, 302)

    def test_other_accounts_are_not_limited(self):
        editor = self.client_class()
        editor.force_login(self.make_user("boss2", group="Editors"))           # Editors use the whole site
        self.assertEqual(editor.get(reverse("main:home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("main:home")).status_code, 200)
