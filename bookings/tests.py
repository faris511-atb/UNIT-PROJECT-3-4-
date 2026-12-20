from unittest import mock

from django.urls import reverse

from bookings.models import Booking, BookingSeat, Showtime
from bookings.test_payments import PaymentTestCase
from main.testing import SiteTestCase

CUSTOMER = {"full_name": "Sara Alharbi", "phone": "0551234567", "email": "sara@example.com"}


class BookingFlowTests(PaymentTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user("sara2", email="sara@example.com")
        self.client.logout()

    def choose_seats(self, seats=("E7", "E8")):
        return self.client.post(reverse("bookings:seats", args=[self.show.id]), {"seat": list(seats)})

    def test_snacks_step_needs_login_and_keeps_the_seats(self):
        response = self.choose_seats()
        self.assertRedirects(response, reverse("bookings:snacks"), fetch_redirect_response=False)
        response = self.client.get(reverse("bookings:snacks"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('bookings:snacks')}")
        self.client.post(reverse("accounts:login"), {"username": "sara2", "password": "Cinema-Pass-2026"})
        self.assertEqual(self.client.session["booking"]["seats"], ["E7", "E8"])

    def test_the_3d_counter_gets_the_real_menu_and_the_tray_lines(self):
        from food.models import MenuItem
        popcorn = MenuItem.objects.create(category="popcorn", name="Caramel Popcorn", description="Sweet and crunchy.",
                                          image="food/caramel.jpg", has_sizes=True, price=25, price_small=20, price_large=30)
        self.client.force_login(self.user)
        self.choose_seats()
        page = self.client.get(reverse("bookings:snacks"))
        self.assertContains(page, 'id="counter-data"')
        item = page.context["counter"]["categories"][0]["items"][0]
        self.assertEqual((item["id"], item["code"], [size["price"] for size in item["sizes"]]),
                         (popcorn.id, "caramel popcorn", [20, 25, 30]))          # the prices come from the database
        answer = self.client.post(reverse("bookings:snacks"), {"action": "add", "item": popcorn.id, "size": "L", "quantity": 1},
                                  headers={"X-Requested-With": "fetch"}).json()
        self.assertEqual(answer["lines"], [{"key": f"{popcorn.id}:L", "item": popcorn.id, "size": "L", "quantity": 1,
                                            "category": "popcorn"}])            # what the tray shows = the order in the session
        self.assertEqual(self.client.session["booking"]["food"], {f"{popcorn.id}:L": 1})

    def test_full_booking_is_linked_to_the_user(self):
        self.client.force_login(self.user)
        self.choose_seats()
        real_lock = Showtime.objects.select_for_update
        with mock.patch.object(Showtime.objects, "select_for_update", wraps=real_lock) as lock:
            self.client.post(reverse("bookings:details"), CUSTOMER)     # holds the seats
            lock.assert_called_once()                                   # the showtime row is locked
        booking = Booking.objects.get()
        response = self.come_back(booking, self.bank.add(booking))
        booking.refresh_from_db()
        self.assertRedirects(response, reverse("bookings:ticket", args=[booking.code]))
        self.assertEqual((booking.user, booking.seats_text, booking.card_last4), (self.user, "E7, E8", "1111"))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.phone, "0551234567")         # kept for the next time
        self.assertIn(booking, self.client.get(reverse("bookings:my_bookings")).context["upcoming"])

    def test_details_are_filled_from_the_account(self):
        self.client.force_login(self.user)
        self.choose_seats()
        form = self.client.get(reverse("bookings:details")).context["form"]
        self.assertEqual(form.initial["email"], "sara@example.com")

    def test_a_taken_seat_rolls_back_everything(self):
        other = self.make_user("omar")
        first = Booking.objects.create(code="MSAAAA1111", showtime=self.show, user=other, full_name="Omar",
                                       phone="0550000000", email="o@example.com", seats_text="E8", total=39)
        self.client.force_login(self.user)
        self.choose_seats(("E7", "E9"))
        # Someone takes E7 before the seats are held for the payment
        BookingSeat.objects.create(booking=first, showtime=self.show, seat="E7", seat_type="standard", price=39)
        response = self.client.post(reverse("bookings:details"), CUSTOMER)
        self.assertRedirects(response, reverse("bookings:seats", args=[self.show.id]))
        self.assertEqual(Booking.objects.count(), 1)                    # transaction.atomic: nothing was saved
        self.assertFalse(BookingSeat.objects.filter(seat="E9").exists())

    def test_cancel_only_own_booking(self):
        booking = Booking.objects.create(code="MSBBBB2222", showtime=self.show, user=self.user, full_name="Sara",
                                         phone="0551234567", email="s@example.com", seats_text="A1", total=39)
        BookingSeat.objects.create(booking=booking, showtime=self.show, seat="A1", seat_type="standard", price=39)
        url = reverse("bookings:cancel", args=[booking.code])
        self.client.force_login(self.make_user("omar"))
        self.client.post(url)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.client.force_login(self.user)
        self.client.post(url)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertFalse(BookingSeat.objects.filter(seat="A1").exists())

    def test_reports_need_view_booking(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("bookings:reports")).status_code, 403)
        self.client.force_login(self.make_user("ed", group="Editors"))                # Editors: movies and actors only
        self.assertEqual(self.client.get(reverse("bookings:reports")).status_code, 403)
        self.client.force_login(self.make_user("boss", perms=["bookings.view_booking"], is_staff=True))
        self.assertEqual(self.client.get(reverse("bookings:reports")).status_code, 200)


class EmailAndPrivacyTests(PaymentTestCase):
    def book(self):
        self.client.force_login(self.user)
        self.client.post(reverse("bookings:seats", args=[self.show.id]), {"seat": ["E7"]})
        self.client.post(reverse("bookings:details"), {**CUSTOMER, "email": "other@example.com"})
        booking = Booking.objects.get()
        self.come_back(booking, self.bank.add(booking))
        booking.refresh_from_db()
        return booking

    def test_ticket_is_emailed_to_the_checkout_email(self):
        from django.core import mail
        booking = self.book()
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["other@example.com"])             # the email typed at checkout
        self.assertIn(booking.code, email.subject)
        html = email.alternatives[0][0]
        self.assertIn("cid:qr0", html)                                 # the QR of the ticket, inside the email
        self.assertIn("E7", html)
        self.assertIsNotNone(booking.ticket_emailed_at)

    def test_email_failure_does_not_break_the_booking(self):
        import smtplib
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=smtplib.SMTPException("down")):
            booking = self.book()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.tickets.count(), 1)
        self.assertIsNone(booking.ticket_emailed_at)

    def test_resend_only_by_owner(self):
        from django.core import mail
        booking = self.book()
        url = reverse("bookings:email_ticket", args=[booking.code])
        self.client.force_login(self.make_user("omar"))
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.user)
        self.client.post(url)
        self.assertEqual(len(mail.outbox), 2)

    def test_another_customer_cannot_open_the_ticket(self):
        booking = self.book()
        url = reverse("bookings:ticket", args=[booking.code])
        self.assertEqual(self.client.get(url).status_code, 200)
        other = self.client_class()
        other.force_login(self.make_user("omar"))
        self.assertEqual(other.get(url).status_code, 403)
        anonymous = self.client_class()
        self.assertRedirects(anonymous.get(url), f"{reverse('accounts:login')}?next={url}")
        staff = self.client_class()
        staff.force_login(self.make_user("boss", perms=["bookings.view_booking"], is_staff=True))
        self.assertEqual(staff.get(url).status_code, 200)              # the team can open any booking

    def test_cancel_asks_first(self):
        booking = self.book()
        url = reverse("bookings:cancel", args=[booking.code])
        self.assertContains(self.client.get(url), "Cancel this booking?")
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.client.post(url)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)


class DashboardTests(SiteTestCase):
    def test_staff_home_is_the_dashboard(self):
        movie = self.make_movie()
        show = self.make_showtime(movie, "imax")
        booking = Booking.objects.create(code="CCTEST0001", showtime=show, full_name="Sara", phone="0551234567",
                                         email="s@example.com", seats_text="A1, A2", total=150, food_total=12)
        for seat in ("A1", "A2"):
            BookingSeat.objects.create(booking=booking, showtime=show, seat=seat, seat_type="imax", price=69)
        boss = self.make_user("boss", is_staff=True, is_superuser=True)
        self.client.force_login(boss)
        response = self.client.get(reverse("main:home"))
        self.assertTemplateUsed(response, "bookings/dashboard.html")
        self.assertEqual(response.context["totals"]["tickets"], 2)
        self.assertEqual(response.context["totals"]["ticket_revenue"], 138)
        self.assertEqual(response.context["totals"]["food"], 12)
        self.assertEqual(response.context["movies"][0]["tickets"], 2)
        top = [x for x in response.context["experiences"] if x["is_top"]]
        self.assertEqual(top[0]["key"], "imax")
        # ?view=site shows the visitors' home
        self.assertTemplateUsed(self.client.get(reverse("main:home") + "?view=site"), "main/home.html")

    def test_customers_get_the_normal_home(self):
        self.client.force_login(self.make_user("sara"))
        self.assertTemplateUsed(self.client.get(reverse("main:home")), "main/home.html")
