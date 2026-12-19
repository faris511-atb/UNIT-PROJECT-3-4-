"""Branch accounts: the link between an account and its branch, who may manage a branch, and one branch's numbers."""

from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError
from django.utils import timezone

from bookings import stats
from bookings.models import Booking, BookingSeat, Cinema, Hall, Showtime
from branches.access import branch_of, can_manage_branch
from branches.models import BranchStaff
from main.testing import SiteTestCase


class BranchStaffTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.movie = self.make_movie()
        self.north = Cinema.objects.create(name="North Branch", area="North Mall", district="Riyadh")
        self.south = Cinema.objects.create(name="South Branch", area="South Mall", district="Riyadh")
        self.manager = self.make_user("north_manager")
        BranchStaff.objects.create(user=self.manager, cinema=self.north)

    def book(self, cinema, code, price, status=Booking.Status.CONFIRMED):
        hall = Hall.objects.create(cinema=cinema, name=f"Hall {code}", experience="standard")
        show = Showtime.objects.create(movie=self.movie, hall=hall, starts_at=timezone.now() + timedelta(days=1))
        booking = Booking.objects.create(code=code, showtime=show, full_name="Nora", phone="0500000000",
                                         email="x@example.com", seats_text="A1", tickets_total=price, total=price,
                                         status=status)
        if status == Booking.Status.CONFIRMED:
            BookingSeat.objects.create(booking=booking, showtime=show, seat="A1", seat_type="regular", price=price)
        return booking

    def test_an_account_belongs_to_one_branch(self):
        self.assertEqual(branch_of(self.manager), self.north)
        self.assertEqual(self.north.staff.get().user, self.manager)
        with self.assertRaises(IntegrityError):
            BranchStaff.objects.create(user=self.manager, cinema=self.south)

    def test_a_branch_can_have_several_accounts(self):
        BranchStaff.objects.create(user=self.make_user("north_two"), cinema=self.north)
        self.assertEqual(self.north.staff.count(), 2)

    def test_who_can_manage_a_branch(self):
        self.assertTrue(can_manage_branch(self.manager, self.north))
        self.assertFalse(can_manage_branch(self.manager, self.south))
        self.assertFalse(can_manage_branch(self.make_user("customer"), self.north))
        self.assertFalse(can_manage_branch(AnonymousUser(), self.north))
        boss = self.make_user("boss", is_superuser=True, is_staff=True)
        self.assertTrue(can_manage_branch(boss, self.south))
        self.assertIsNone(branch_of(boss))

    def test_the_numbers_of_one_branch(self):
        self.book(self.north, "NORTH0000001", 39)
        self.book(self.south, "SOUTH0000001", 69)
        self.book(self.north, "NORTH0000002", 49, status=Booking.Status.CANCELLED)
        self.assertEqual(stats.totals("online", self.north)["revenue"], 39)
        self.assertEqual(stats.totals("online", self.north)["cancelled"], 1)
        self.assertEqual(stats.totals("online", self.south)["revenue"], 69)
        self.assertEqual(stats.totals("online")["revenue"], 108)          # no branch: every branch
        self.assertEqual([m["revenue"] for m in stats.movies_table("online", self.south)], [69])
        self.assertEqual(sum(r["total"] for r in stats.daily_sales("online", cinema=self.north)), 39)

    def test_deleting_the_account_removes_the_link_only(self):
        self.manager.delete()
        self.assertFalse(BranchStaff.objects.exists())
        self.assertTrue(Cinema.objects.filter(id=self.north.id).exists())
