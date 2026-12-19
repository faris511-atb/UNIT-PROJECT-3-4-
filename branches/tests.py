"""Branch accounts: each branch sees only its own sales and bookings, and can add halls."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking, BookingSeat, Cinema, Hall, Showtime
from branches.models import BranchStaff
from main.testing import SiteTestCase


class BranchBase(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.movie = self.make_movie()
        self.north = Cinema.objects.create(name="North Branch", area="North Mall", district="Riyadh")
        self.south = Cinema.objects.create(name="South Branch", area="South Mall", district="Riyadh")
        self.north_hall = Hall.objects.create(cinema=self.north, name="Hall 1", experience="standard")
        self.south_hall = Hall.objects.create(cinema=self.south, name="Hall 1", experience="imax")
        self.north_booking = self.book(self.north_hall, "NORTH0000001", "Nora North", 39)
        self.south_booking = self.book(self.south_hall, "SOUTH0000001", "Sami South", 69)
        self.manager = self.make_user("north_manager")
        BranchStaff.objects.create(user=self.manager, cinema=self.north)
        self.client.force_login(self.manager)

    def book(self, hall, code, name, price):
        show = Showtime.objects.create(movie=self.movie, hall=hall, starts_at=timezone.now() + timedelta(days=1))
        booking = Booking.objects.create(code=code, showtime=show, full_name=name, phone="0500000000",
                                         email="x@example.com", seats_text="A1", tickets_total=price, total=price,
                                         status=Booking.Status.CONFIRMED)
        BookingSeat.objects.create(booking=booking, showtime=show, seat="A1", seat_type="regular", price=price)
        return booking


class BranchTests(BranchBase):
    def test_branch_sees_only_its_own_sales_and_bookings(self):
        response = self.client.get(reverse("branches:home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["cinema"], self.north)
        self.assertEqual(response.context["totals"]["revenue"], 39)
        self.assertEqual(response.context["totals"]["tickets"], 1)
        self.assertContains(response, "NORTH0000001")
        self.assertNotContains(response, "SOUTH0000001")

    def test_home_page_sends_the_branch_account_to_its_dashboard(self):
        self.assertRedirects(self.client.get(reverse("main:home")), reverse("branches:home"))

    def test_logging_in_opens_the_branch_dashboard(self):
        self.client.logout()
        manager = self.make_user("north_two")
        BranchStaff.objects.create(user=manager, cinema=self.north)
        response = self.client.post(reverse("accounts:login"), {"username": "north_two", "password": "Cinema-Pass-2026"})
        self.assertRedirects(response, reverse("branches:home"))

    def test_branch_can_open_the_tickets_of_its_branch_only(self):
        self.assertEqual(self.client.get(reverse("bookings:ticket", args=["NORTH0000001"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("bookings:ticket", args=["SOUTH0000001"])).status_code, 403)

    def test_search_and_filters(self):
        Booking.objects.filter(id=self.north_booking.id).update(status=Booking.Status.CANCELLED)
        response = self.client.get(reverse("branches:home"), {"status": "confirmed"})
        self.assertNotContains(response, "NORTH0000001")
        response = self.client.get(reverse("branches:home"), {"q": "Nora"})
        self.assertContains(response, "NORTH0000001")

    def test_a_customer_has_no_branch_page(self):
        self.client.force_login(self.make_user("customer"))
        self.assertEqual(self.client.get(reverse("branches:home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("branches:dashboard", args=[self.north.id])).status_code, 403)

    def test_branch_cannot_open_another_branch(self):
        self.assertEqual(self.client.get(reverse("branches:dashboard", args=[self.south.id])).status_code, 403)


class BranchOnlyTests(BranchBase):
    """A branch account sees only its branch's pages: no booking, no customer pages."""

    def test_customer_pages_send_it_back_to_the_branch_dashboard(self):
        show = self.north_booking.showtime
        for url in [reverse("main:home"), reverse("movies:all"), reverse("bookings:showtimes", args=[self.movie.id]),
                    reverse("bookings:seats", args=[show.id]), reverse("bookings:my_bookings"),
                    reverse("accounts:profile"), reverse("food:menu"), reverse("main:home") + "?view=site"]:
            self.assertRedirects(self.client.get(url), reverse("branches:home"), msg_prefix=url)

    def test_it_cannot_book(self):
        response = self.client.post(reverse("bookings:seats", args=[self.north_booking.showtime.id]), {"seats": "B5"})
        self.assertRedirects(response, reverse("branches:home"))
        self.assertEqual(Booking.objects.count(), 2)

    def test_scanner_only_when_it_has_the_permission(self):
        self.assertRedirects(self.client.get(reverse("bookings:ticket_scanner")), reverse("branches:home"))
        from django.contrib.auth.models import Permission
        self.manager.user_permissions.add(Permission.objects.get(codename="check_in_ticket"))
        self.assertEqual(self.client.get(reverse("bookings:ticket_scanner")).status_code, 200)

    def test_a_staff_branch_account_keeps_the_whole_site(self):
        self.manager.is_staff = True
        self.manager.save()
        self.assertEqual(self.client.get(reverse("movies:all")).status_code, 200)

