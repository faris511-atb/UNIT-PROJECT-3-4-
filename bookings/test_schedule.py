"""Scheduling a movie's showtimes from Edit Movie (bookings/schedule.py)."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking, BookingSeat, Cinema, Hall, Showtime
from main.testing import SiteTestCase


class ScheduleTests(SiteTestCase):
    def setUp(self):
        self.movie = self.make_movie()
        cinema = Cinema.objects.create(name="ClassicCinema Riyadh Park", area="Riyadh Park", district="Riyadh")
        self.imax = Hall.objects.create(cinema=cinema, name="Hall 2", experience="imax")
        self.boss = self.make_user("boss", is_superuser=True, is_staff=True)
        self.tomorrow = timezone.localdate() + timedelta(days=1)

    def add(self, **values):
        data = {"hall": self.imax.id, "first_day": self.tomorrow.isoformat(), "times": "16:45, 19:30, 22:15", "days": 1}
        return self.client.post(reverse("bookings:add_showtimes", args=[self.movie.id]), {**data, **values})

    def test_add_times_for_some_days(self):
        self.client.force_login(self.boss)
        response = self.add(days=3)
        self.assertRedirects(response, reverse("movies:edit", args=[self.movie.id]) + "#showtimes",
                             fetch_redirect_response=False)
        shows = Showtime.objects.filter(movie=self.movie, hall=self.imax).order_by("starts_at")
        self.assertEqual(shows.count(), 9)
        first = timezone.localtime(shows[0].starts_at)
        self.assertEqual((first.date(), first.hour, first.minute), (self.tomorrow, 16, 45))
        # the customers see them on the booking page
        page = self.client.get(reverse("bookings:showtimes", args=[self.movie.id])).content.decode()
        self.assertIn("4:45 PM", page)

    def test_the_edit_page_lists_the_coming_showtimes(self):
        self.client.force_login(self.boss)
        self.add(times="20:00")
        page = self.client.get(reverse("movies:edit", args=[self.movie.id])).content.decode()
        self.assertIn('id="showtimes"', page)
        self.assertIn("8:00 PM", page)
        self.assertIn("ClassicCinema Riyadh Park", page)

    def test_a_hall_needs_a_gap_between_two_showings(self):
        other = self.make_movie("Titanic", year=1997)
        start = timezone.make_aware(timezone.datetime.combine(self.tomorrow, timezone.datetime.min.time())) + timedelta(hours=19)
        Showtime.objects.create(movie=other, hall=self.imax, starts_at=start)
        self.client.force_login(self.boss)
        response = self.add(times="20:30")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Titanic")                       # the error says what is already there
        self.assertFalse(Showtime.objects.filter(movie=self.movie).exists())
        self.assertEqual(self.add(times="21:30").status_code, 302)     # 2 hours 30 later: fine

    def test_times_too_close_or_in_the_past_or_wrong(self):
        self.client.force_login(self.boss)
        self.assertContains(self.add(times="19:00, 20:00"), "too close")
        self.assertContains(self.add(first_day=(timezone.localdate() - timedelta(days=1)).isoformat()), "in the past")
        self.assertContains(self.add(times="7pm"), "is not a time")
        self.assertFalse(Showtime.objects.exists())

    def test_a_showtime_with_sold_seats_cannot_be_deleted(self):
        show = self.make_showtime(self.movie)
        sold = self.make_showtime(self.movie, experience="imax", hours=72)
        booking = Booking.objects.create(showtime=sold, code="TESTSOLD01", full_name="Sara", email="s@example.com",
                                         phone="0500000000", seats_text="E7", total=39, status=Booking.Status.CONFIRMED)
        BookingSeat.objects.create(booking=booking, showtime=sold, seat="E7", seat_type="standard", price=39)
        self.client.force_login(self.boss)
        self.client.post(reverse("bookings:delete_showtime", args=[sold.id]))
        self.client.post(reverse("bookings:delete_showtime", args=[show.id]))
        self.assertTrue(Showtime.objects.filter(id=sold.id).exists())
        self.assertFalse(Showtime.objects.filter(id=show.id).exists())

    def test_only_the_team_with_the_permission(self):
        self.client.force_login(self.make_user("ed", group="Editors"))
        self.assertEqual(self.add().status_code, 403)
        page = self.client.get(reverse("movies:edit", args=[self.movie.id])).content.decode()
        self.assertNotIn('id="showtimes"', page)                      # Editors: movies and actors only
        self.client.force_login(self.make_user("sara"))
        self.assertEqual(self.add().status_code, 403)
        self.assertFalse(Showtime.objects.exists())

    def test_after_adding_a_movie_the_admin_goes_to_its_showtimes(self):
        from main.testing import image
        self.client.force_login(self.boss)
        response = self.client.post(reverse("movies:add"), {
            "title": "Dune", "description": "A young man travels to a desert planet to protect his family and its people.", "release_year": 2021, "category": "scifi", "age_rating": "13+",
            "featured_image": image()})
        movie = type(self.movie).objects.get(title="Dune")
        self.assertRedirects(response, reverse("movies:edit", args=[movie.id]) + "#showtimes",
                             fetch_redirect_response=False)
