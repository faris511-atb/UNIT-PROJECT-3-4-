"""The e-tickets through the Mailjet API (main/mail_api.py): used on Railway, where SMTP is blocked.
Mailjet is never called: requests.post is replaced by a fake that records what would be sent."""

import base64
from unittest import mock

import requests
from django.test import override_settings

from bookings.models import EmailDelivery
from bookings.test_payments import PaymentTestCase
from main import mail_api

MAILJET = dict(EMAIL_LOG_TO_CONSOLE=False, EMAIL_PROVIDER="mailjet", EMAIL_BACKEND="main.mail_api.MailjetEmailBackend",
               MAILJET_API_KEY="test-public", MAILJET_SECRET_KEY="test-private",
               DEFAULT_FROM_EMAIL="ClassicCinema <tickets@example.com>")


def answer(status=200, body=None):
    response = mock.Mock(status_code=status)
    response.json.return_value = body if body is not None else {"Messages": [{"Status": "success"}]}
    return response


@override_settings(**MAILJET)
class MailjetTests(PaymentTestCase):
    def pay(self, seats=("E7", "E8")):
        booking = self.start_checkout(seats)
        self.come_back(booking, self.bank.add(booking))
        booking.refresh_from_db()
        return booking

    def test_the_tickets_go_through_the_api_with_the_qr_images_inside(self):
        with mock.patch("main.mail_api.requests.post", return_value=answer()) as post:
            booking = self.pay()
        self.assertEqual(post.call_count, 1)
        url, kwargs = post.call_args.args[0], post.call_args.kwargs
        self.assertEqual(url, "https://api.mailjet.com/v3.1/send")
        self.assertEqual(kwargs["auth"], ("test-public", "test-private"))
        message = kwargs["json"]["Messages"][0]
        self.assertEqual(message["From"], {"Email": "tickets@example.com", "Name": "ClassicCinema"})
        self.assertEqual(message["To"], [{"Email": "sara.checkout@example.com"}])
        self.assertIn(booking.code, message["Subject"])
        self.assertIn('src="cid:qr0"', message["HTMLPart"])
        self.assertIn(booking.code, message["TextPart"])
        inline = {item["ContentID"]: item for item in message["InlinedAttachments"]}
        self.assertLessEqual({"qr0", "qr1", "logo", "header"}, set(inline))
        self.assertEqual(inline["qr0"]["ContentType"], "image/png")
        self.assertTrue(base64.b64decode(inline["qr0"]["Base64Content"]).startswith(b"\x89PNG"))
        self.assertNotIn("Attachments", message)                   # the images are inside the email, not files
        delivery = EmailDelivery.objects.get()
        self.assertEqual((delivery.status, delivery.provider), ("sent", "mailjet"))
        self.assertIsNotNone(booking.ticket_emailed_at)

    def test_wrong_keys_are_not_tried_again_and_the_booking_stays_confirmed(self):
        refused = answer(401, {"ErrorMessage": "API key authentication/authorization failure"})
        with mock.patch("main.mail_api.requests.post", return_value=refused) as post:
            booking = self.pay(("A1",))
        self.assertEqual(post.call_count, 1)
        delivery = EmailDelivery.objects.get()
        self.assertEqual((delivery.status, delivery.provider), ("failed", "mailjet"))
        self.assertIn("401", delivery.error)
        self.assertNotIn("test-private", delivery.error)              # the secret is never saved
        self.assertEqual(booking.status, booking.Status.CONFIRMED)
        self.assertIsNone(booking.ticket_emailed_at)

    def test_an_unverified_sender_is_explained(self):
        body = {"Messages": [{"Status": "error", "Errors": [{"ErrorMessage": "Sender is not authorized"}]}]}
        with mock.patch("main.mail_api.requests.post", return_value=answer(400, body)):
            self.pay(("A1",))
        self.assertIn("Sender is not authorized", EmailDelivery.objects.get().error)

    def test_a_network_problem_is_tried_once_more(self):
        calls = [requests.ConnectionError("down"), answer()]
        with mock.patch("main.mail_api.requests.post", side_effect=calls) as post, \
                mock.patch("bookings.emails.time.sleep"):
            self.pay(("A1",))
        self.assertEqual(post.call_count, 2)
        self.assertEqual(EmailDelivery.objects.get().status, "sent")

    def test_a_server_error_twice_is_a_failed_delivery(self):
        with mock.patch("main.mail_api.requests.post", return_value=answer(503, {})) as post, \
                mock.patch("bookings.emails.time.sleep"):
            self.pay(("A1",))
        self.assertEqual(post.call_count, 2)
        self.assertEqual(EmailDelivery.objects.get().status, "failed")


class MailjetMessageTests(PaymentTestCase):
    def test_plain_files_and_reply_to(self):
        from django.core.mail import EmailMessage

        message = EmailMessage("Hi", "Body", "Team <team@example.com>", ["a@example.com"], cc=["b@example.com"],
                               reply_to=["help@example.com"])
        message.attach("notes.txt", "hello", "text/plain")
        data = mail_api.to_mailjet(message)
        self.assertEqual(data["TextPart"], "Body")
        self.assertEqual(data["Cc"], [{"Email": "b@example.com"}])
        self.assertEqual(data["ReplyTo"], {"Email": "help@example.com"})
        self.assertEqual(data["Attachments"][0]["Filename"], "notes.txt")
        self.assertEqual(base64.b64decode(data["Attachments"][0]["Base64Content"]), b"hello")
        self.assertNotIn("InlinedAttachments", data)
