"""Small helpers for the unit tests (python manage.py test)."""

import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.roles import setup_roles

# A real 1x1 GIF, so ImageField accepts it
GIF = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
       b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")

User = get_user_model()


def image(name="test.gif"):
    return SimpleUploadedFile(name, GIF, content_type="image/gif")


class SiteTestCase(TestCase):
    """Uploads go to a temporary folder that is deleted after the tests. The groups are made like after migrate."""

    @classmethod
    def setUpClass(cls):
        cls._media = tempfile.mkdtemp()
        cls._media_override = override_settings(MEDIA_ROOT=cls._media, OPENAI_API_KEY="")   # the tests never call OpenAI
        cls._media_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._media_override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)

    def setUp(self):
        setup_roles()

    # ------------------------------------------------------------ makers
    def make_user(self, username="sara", group=None, password="Cinema-Pass-2026", perms=(), **extra):
        """perms: single permissions like "bookings.view_booking" (for a team member outside the groups)."""
        from django.contrib.auth.models import Permission
        user = User.objects.create_user(username=username, password=password,
                                        email=extra.pop("email", f"{username}@example.com"),
                                        first_name=extra.pop("first_name", username.title()), **extra)
        if group:
            user.groups.add(Group.objects.get(name=group))
        for perm in perms:
            app_label, codename = perm.split(".")
            user.user_permissions.add(Permission.objects.get(content_type__app_label=app_label, codename=codename))
        return user

    def make_movie(self, title="Inception", category="scifi", year=2010, age="13+"):
        from movies.models import Movie
        return Movie.objects.create(title=title, description="A thief who steals secrets from dreams.",
                                    release_year=year, category=category, age_rating=age, featured_image=image())

    def make_showtime(self, movie, experience="standard", hours=48):
        from bookings.models import Cinema, Hall, Showtime
        cinema, _ = Cinema.objects.get_or_create(name="ClassicCinema Test", defaults={"area": "Test", "district": "Riyadh"})
        hall, _ = Hall.objects.get_or_create(cinema=cinema, name=f"Hall {experience}", experience=experience)
        return Showtime.objects.create(movie=movie, hall=hall, starts_at=timezone.now() + timedelta(hours=hours))
