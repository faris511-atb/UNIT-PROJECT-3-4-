import re

from django.test import override_settings
from django.urls import reverse

from main.testing import SiteTestCase


class ThemeAndErrorPagesTests(SiteTestCase):
    def test_theme_cookie_sets_the_theme_on_every_page(self):
        self.client.cookies["theme"] = "light"
        for url in [reverse("movies:all"), reverse("actors:all"), reverse("food:menu"), reverse("accounts:login")]:
            self.assertContains(self.client.get(url), 'data-theme="light"')

    def test_default_theme_is_dark_and_bad_cookie_is_ignored(self):
        self.client.cookies["theme"] = "<script>"
        self.assertContains(self.client.get(reverse("movies:all")), 'data-theme="dark"')

    @override_settings(DEBUG=False)
    def test_missing_record_shows_the_404_page(self):
        response = self.client.get(reverse("movies:detail", args=[999999]))
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "This scene was cut", status_code=404)


class ArabicTests(SiteTestCase):
    """Arabic is the default language (right to left); English is one click away and stays chosen."""

    @override_settings(LANGUAGE_CODE="ar")
    def test_the_site_opens_in_arabic_right_to_left(self):
        page = self.client.get(reverse("main:home"))
        self.assertContains(page, '<html lang="ar" dir="rtl"')
        self.assertContains(page, "الرئيسية")
        self.assertContains(page, "main/css/rtl.css")                    # Thmanyah Sans and the right-to-left fixes
        self.assertEqual(page["Content-Language"], "ar")

    @override_settings(LANGUAGE_CODE="ar")
    def test_the_switch_keeps_english(self):
        answer = self.client.post(reverse("set_language"), {"language": "en", "next": reverse("movies:all")})
        self.assertRedirects(answer, reverse("movies:all"), fetch_redirect_response=False)
        page = self.client.get(reverse("movies:all"))
        self.assertContains(page, '<html lang="en" dir="ltr"')
        self.assertContains(page, "All Movies")
        self.client.post(reverse("set_language"), {"language": "ar", "next": "/"})
        self.assertContains(self.client.get(reverse("movies:all")), "كل الأفلام")

    def test_javascript_texts_are_translated(self):
        self.client.cookies["language"] = "ar"
        catalog = self.client.get(reverse("javascript-catalog")).content.decode()
        self.assertIn("\\u0627\\u062e\\u062a\\u0631 \\u0647\\u0630\\u0627 \\u0627\\u0644\\u0645\\u0642\\u0639\\u062f", catalog)  # Choose this seat

    def test_every_text_has_an_arabic_translation(self):
        from django.conf import settings
        text = (settings.BASE_DIR / "locale" / "ar" / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
        missing = []
        for entry in text.split("\n\n")[1:]:                          # the first one is the header
            if entry.startswith("#~") or 'msgid "Classic"' in entry:   # old texts; the logo stays English
                continue
            self.assertNotIn("#, fuzzy", entry)
            if re.search(r'msgstr(\[\d\])? ""\n(?!")', entry + "\n"):    # an empty translation
                missing.append(entry)
        self.assertEqual(missing, [])


class AiTests(SiteTestCase):
    """The AI features. OpenAI is never called in the tests: main.ai.ask_ai is replaced by a fake answer (mock)."""

    def add_reviews(self, movie, count):
        from movies.models import Review
        for i in range(count):
            Review.objects.create(movie=movie, score=4, text=f"Sample review number {i} about the movie.")

    def test_review_summary_is_written_in_both_languages_after_a_new_review(self):
        from unittest import mock
        movie = self.make_movie()
        self.add_reviews(movie, 2)
        self.client.force_login(self.make_user("sara"))
        answer = '{"en": "Most viewers loved the dream scenes.", "ar": "أحب معظم المشاهدين مشاهد الأحلام."}'
        with mock.patch("main.ai.ask_ai", return_value=answer) as fake:
            self.client.post(reverse("movies:detail", args=[movie.id]), {"score": 5, "text": "A great movie to watch."})
        fake.assert_called_once()
        movie.refresh_from_db()
        self.assertEqual((movie.ai_summary, movie.ai_summary_count), ("Most viewers loved the dream scenes.", 3))
        self.assertContains(self.client.get(reverse("movies:detail", args=[movie.id])), "Most viewers loved the dream scenes.")
        self.client.cookies["language"] = "ar"
        self.assertContains(self.client.get(reverse("movies:detail", args=[movie.id])), "أحب معظم المشاهدين")

    def test_the_site_works_without_a_key(self):
        movie = self.make_movie()
        self.add_reviews(movie, 3)
        self.client.force_login(self.make_user("sara"))
        response = self.client.post(reverse("movies:detail", args=[movie.id]), {"score": 5, "text": "A great movie to watch."})
        self.assertEqual(response.status_code, 302)
        movie.refresh_from_db()
        self.assertEqual(movie.ai_summary, "")

    def test_tonight_suggests_only_movies_showing_this_week(self):
        from unittest import mock
        movie = self.make_movie()
        self.make_showtime(movie)
        self.assertRedirects(self.client.get(reverse("main:tonight")),
                             f"{reverse('accounts:login')}?next={reverse('main:tonight')}")
        self.client.force_login(self.make_user("sara"))
        answer = f"{movie.id} | Clever and exciting, perfect for a night out.\n999 | A movie that doesn't exist."
        with mock.patch("main.ai.ask_ai", return_value=answer):
            response = self.client.post(reverse("main:tonight"), {"mood": "something clever"})
        self.assertContains(response, "Clever and exciting")
        self.assertContains(response, movie.title)
        self.assertNotContains(response, "A movie that")

    def test_tonight_when_the_ai_does_not_answer(self):
        from unittest import mock
        self.make_showtime(self.make_movie())
        self.client.force_login(self.make_user("sara"))
        with mock.patch("main.ai.ask_ai", return_value=""):
            response = self.client.post(reverse("main:tonight"), {"mood": "something funny"})
        self.assertContains(response, "available right now")

    def test_the_ai_answers_in_the_visitors_language(self):
        from unittest import mock
        self.make_showtime(self.make_movie())
        self.client.force_login(self.make_user("sara"))
        self.client.cookies["language"] = "ar"
        with mock.patch("main.ai.ask_ai", return_value="") as fake:
            self.client.post(reverse("main:tonight"), {"mood": "شيء مضحك"})
        self.assertIn("Write in Arabic", fake.call_args[0][0])

    def test_sales_report_for_the_team_only(self):
        from unittest import mock
        url = reverse("bookings:ai_report")
        self.client.force_login(self.make_user("sara"))
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.make_user("nora", perms=["bookings.view_booking"], is_staff=True))
        with mock.patch("main.ai.ask_ai", return_value="Interstellar sold the most tickets.") as fake:
            response = self.client.post(url + "?source=online")
        self.assertContains(response, "Interstellar sold the most tickets.")
        self.assertIn("Sales shown: Online", fake.call_args[0][1])


class ShareCardTests(SiteTestCase):
    """The card shown when a link is shared: Open Graph / Twitter tags with full links, and the tab icons."""

    def meta(self, html, attribute, name):
        match = re.search(rf'<meta {attribute}="{re.escape(name)}" content="([^"]*)"', html)
        return match.group(1) if match else None

    def test_home_has_the_site_card_and_the_icons(self):
        html = self.client.get(reverse("main:home")).content.decode()
        self.assertEqual(self.meta(html, "property", "og:title"), "ClassicCinema: book your movie tickets")
        self.assertTrue(self.meta(html, "property", "og:image").startswith("http://testserver/static/"))
        self.assertTrue(self.meta(html, "property", "og:image").endswith("og-image.jpg"))
        self.assertEqual(self.meta(html, "name", "twitter:card"), "summary_large_image")
        self.assertEqual(self.meta(html, "property", "og:url"), "http://testserver/")
        self.assertTrue(self.meta(html, "name", "description"))
        self.assertIn("favicon.ico", html)
        self.assertIn('rel="apple-touch-icon"', html)

    def test_a_movie_shares_its_own_title_text_and_poster(self):
        movie = self.make_movie(title="Inception")
        html = self.client.get(reverse("movies:detail", args=[movie.id])).content.decode()
        self.assertEqual(self.meta(html, "property", "og:title"), "Inception")
        self.assertEqual(self.meta(html, "property", "og:type"), "video.movie")
        self.assertEqual(self.meta(html, "property", "og:image"), "http://testserver" + movie.featured_image.url)
        self.assertEqual(self.meta(html, "property", "og:url"), f"http://testserver/movies/{movie.id}/")
