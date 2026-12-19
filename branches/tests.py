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

    def test_branch_cannot_open_another_branch(self):
        self.assertEqual(self.client.get(reverse("branches:dashboard", args=[self.south.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("branches:hall_add", args=[self.south.id])).status_code, 403)
        url = reverse("branches:hall_edit", args=[self.south.id, self.south_hall.id])
        self.assertEqual(self.client.post(url, {"name": "Mine", "experience": "standard"}).status_code, 403)

    def test_branch_cannot_use_a_hall_of_another_branch_through_its_own_url(self):
        url = reverse("branches:hall_edit", args=[self.north.id, self.south_hall.id])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_home_page_sends_the_branch_account_to_its_dashboard(self):
        self.assertRedirects(self.client.get(reverse("main:home")), reverse("branches:home"))

    def test_logging_in_opens_the_branch_dashboard(self):
        self.client.logout()
        manager = self.make_user("north_two")
        BranchStaff.objects.create(user=manager, cinema=self.north)
        response = self.client.post(reverse("accounts:login"), {"username": "north_two", "password": "Cinema-Pass-2026"})
        self.assertRedirects(response, reverse("branches:home"))

    def test_add_a_hall(self):
        response = self.client.post(reverse("branches:hall_add", args=[self.north.id]),
                                    {"name": "Hall 7", "experience": "suites"})
        hall = Hall.objects.get(cinema=self.north, name="Hall 7", experience="suites")
        self.assertRedirects(response, reverse("branches:showtimes", args=[self.north.id]) + f"?hall={hall.id}#add")

    def test_hall_names_are_unique_in_a_branch(self):
        response = self.client.post(reverse("branches:hall_add", args=[self.north.id]),
                                    {"name": "hall 1", "experience": "standard"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.north.halls.count(), 1)

    def test_experience_is_locked_once_the_hall_has_showtimes(self):
        url = reverse("branches:hall_edit", args=[self.north.id, self.north_hall.id])
        self.client.post(url, {"name": "Hall One", "experience": "imax"})
        self.north_hall.refresh_from_db()
        self.assertEqual(self.north_hall.name, "Hall One")
        self.assertEqual(self.north_hall.experience, "standard")

    def test_a_hall_with_bookings_is_not_deleted(self):
        self.client.post(reverse("branches:hall_delete", args=[self.north.id, self.north_hall.id]))
        self.assertTrue(Hall.objects.filter(id=self.north_hall.id).exists())

    def test_an_empty_hall_is_deleted_after_the_confirmation(self):
        hall = Hall.objects.create(cinema=self.north, name="Hall 9", experience="standard")
        url = reverse("branches:hall_delete", args=[self.north.id, hall.id])
        self.assertContains(self.client.get(url), "Hall 9")
        self.client.post(url)
        self.assertFalse(Hall.objects.filter(id=hall.id).exists())

    def test_branch_can_open_the_tickets_of_its_branch_only(self):
        self.assertEqual(self.client.get(reverse("bookings:ticket", args=["NORTH0000001"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("bookings:ticket", args=["SOUTH0000001"])).status_code, 403)

    def test_search_and_filters(self):
        Booking.objects.filter(id=self.north_booking.id).update(status=Booking.Status.CANCELLED)
        response = self.client.get(reverse("branches:home"), {"status": "confirmed"})
        self.assertNotContains(response, "NORTH0000001")
        response = self.client.get(reverse("branches:home"), {"q": "Nora"})
        self.assertContains(response, "NORTH0000001")

    def test_branch_accounts_cannot_manage_branches(self):
        self.assertRedirects(self.client.get(reverse("branches:manage")), reverse("branches:home"))
        self.client.post(reverse("branches:account_add", args=[self.north.id]), {
            "username": "sneaky", "password1": "Branch-Pass-2026", "password2": "Branch-Pass-2026"})
        self.assertFalse(BranchStaff.objects.filter(user__username="sneaky").exists())

    def test_a_customer_has_no_branch_page(self):
        self.client.force_login(self.make_user("customer"))
        self.assertEqual(self.client.get(reverse("branches:home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("branches:dashboard", args=[self.north.id])).status_code, 403)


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

    def test_its_navigation_has_only_branch_pages(self):
        response = self.client.get(reverse("branches:home"))
        self.assertContains(response, reverse("branches:showtimes", args=[self.north.id]))
        self.assertNotContains(response, reverse("bookings:my_bookings"))
        self.assertNotContains(response, reverse("movies:all"))
        self.assertNotContains(response, reverse("food:menu"))

    def test_its_pages_still_work(self):
        self.assertEqual(self.client.get(reverse("branches:showtimes", args=[self.north.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("bookings:ticket", args=["NORTH0000001"])).status_code, 200)

    def test_scanner_only_when_it_has_the_permission(self):
        self.assertRedirects(self.client.get(reverse("bookings:ticket_scanner")), reverse("branches:home"))
        from django.contrib.auth.models import Permission
        self.manager.user_permissions.add(Permission.objects.get(codename="check_in_ticket"))
        self.assertEqual(self.client.get(reverse("bookings:ticket_scanner")).status_code, 200)

    def test_a_staff_branch_account_keeps_the_whole_site(self):
        self.manager.is_staff = True
        self.manager.save()
        self.assertEqual(self.client.get(reverse("movies:all")).status_code, 200)


class BranchShowtimeTests(BranchBase):
    """A new hall becomes bookable once the branch adds its showtimes."""

    def schedule(self, cinema, hall, **extra):
        data = {"movie": self.movie.id, "hall": hall.id, "first_day": (timezone.localdate() + timedelta(days=2)).isoformat(),
                "times": "16:00, 19:00", "days": 2, **extra}
        return self.client.post(reverse("branches:showtimes", args=[cinema.id]), data)

    def test_new_hall_gets_showtimes_and_customers_can_book_it(self):
        hall = Hall.objects.create(cinema=self.north, name="Hall 5", experience="imax")
        response = self.schedule(self.north, hall)
        self.assertRedirects(response, reverse("branches:showtimes", args=[self.north.id]) + "#list")
        self.assertEqual(hall.showtimes.count(), 4)
        show = hall.showtimes.first()
        self.client.logout()
        self.assertEqual(self.client.get(reverse("bookings:seats", args=[show.id])).status_code, 200)
        self.assertContains(self.client.get(reverse("bookings:showtimes", args=[self.movie.id]), {"date": (timezone.localdate() + timedelta(days=2)).isoformat()}), "North Branch")

    def test_the_hall_gap_rule_applies(self):
        hall = Hall.objects.create(cinema=self.north, name="Hall 5", experience="standard")
        response = self.schedule(self.north, hall, times="16:00, 17:00")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(hall.showtimes.exists())

    def test_cannot_schedule_in_another_branchs_hall(self):
        self.schedule(self.north, self.south_hall)
        self.assertEqual(self.south_hall.showtimes.count(), 1)       # only the one from setUp
        self.assertEqual(self.schedule(self.south, self.south_hall).status_code, 403)

    def test_delete_an_empty_showtime_but_not_a_sold_one(self):
        empty = Showtime.objects.create(movie=self.movie, hall=self.north_hall,
                                        starts_at=timezone.now() + timedelta(days=3))
        self.client.post(reverse("branches:showtime_delete", args=[self.north.id, empty.id]))
        self.assertFalse(Showtime.objects.filter(id=empty.id).exists())
        sold = self.north_booking.showtime
        self.client.post(reverse("branches:showtime_delete", args=[self.north.id, sold.id]))
        self.assertTrue(Showtime.objects.filter(id=sold.id).exists())


class SuperuserBranchTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.make_user("boss", is_superuser=True, is_staff=True)
        self.client.force_login(self.admin)
        self.cinema = Cinema.objects.create(name="East Branch", area="East Mall", district="Riyadh")

    def test_list_of_branches_and_any_dashboard(self):
        self.assertContains(self.client.get(reverse("branches:manage")), "East Branch")
        self.assertEqual(self.client.get(reverse("branches:dashboard", args=[self.cinema.id])).status_code, 200)
        self.assertRedirects(self.client.get(reverse("branches:home")), reverse("branches:manage"))

    def test_add_a_branch(self):
        response = self.client.post(reverse("branches:manage"), {"name": "West Branch", "area": "West Mall",
                                                                 "district": "Riyadh", "description": ""})
        west = Cinema.objects.get(name="West Branch")
        self.assertRedirects(response, reverse("branches:dashboard", args=[west.id]))

    def test_make_a_branch_account_that_can_log_in(self):
        response = self.client.post(reverse("branches:account_add", args=[self.cinema.id]), {
            "username": "east", "first_name": "East", "email": "east@example.com",
            "password1": "Branch-Pass-2026", "password2": "Branch-Pass-2026"})
        self.assertRedirects(response, reverse("branches:manage"))
        link = BranchStaff.objects.get(user__username="east")
        self.assertEqual(link.cinema, self.cinema)
        self.assertFalse(link.user.is_staff)
        self.client.logout()
        self.assertTrue(self.client.login(username="east", password="Branch-Pass-2026"))
        self.assertEqual(self.client.get(reverse("branches:home")).context["cinema"], self.cinema)

    def test_remove_an_account_from_a_branch(self):
        user = self.make_user("east")
        BranchStaff.objects.create(user=user, cinema=self.cinema)
        self.client.post(reverse("branches:account_remove", args=[self.cinema.id, user.id]))
        self.assertFalse(BranchStaff.objects.filter(user=user).exists())
        self.assertTrue(type(user).objects.filter(id=user.id).exists())
