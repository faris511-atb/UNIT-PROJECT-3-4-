from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse

from main.testing import SiteTestCase, image
from movies.models import Movie, Review
from movies.views import movies_with_scores


class PermissionTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.movie = self.make_movie()

    def test_anonymous_is_sent_to_login(self):
        url = reverse("movies:add")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_user_without_permission_gets_403(self):
        self.client.force_login(self.make_user("sara"))
        for url in [reverse("movies:add"), reverse("movies:edit", args=[self.movie.id]),
                    reverse("movies:delete", args=[self.movie.id]), reverse("movies:moderate_reviews")]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.client.post(reverse("movies:delete", args=[self.movie.id]))
        self.assertTrue(Movie.objects.filter(id=self.movie.id).exists())

    def test_editor_can_add_and_delete(self):
        self.client.force_login(self.make_user("ed", group="Editors"))
        response = self.client.post(reverse("movies:add"), {
            "title": "Dune", "description": "A young man on a desert planet full of danger.", "release_year": 2021,
            "category": "scifi", "age_rating": "13+", "featured_image": image()})
        dune = Movie.objects.get(title="Dune")
        self.assertRedirects(response, reverse("movies:detail", args=[dune.id]))
        self.client.post(reverse("movies:delete", args=[dune.id]))
        self.assertFalse(Movie.objects.filter(title="Dune").exists())

    def test_buttons_follow_perms(self):
        url = reverse("movies:detail", args=[self.movie.id])
        self.client.force_login(self.make_user("sara"))
        self.assertNotContains(self.client.get(url), reverse("movies:edit", args=[self.movie.id]))
        self.client.force_login(self.make_user("ed", group="Editors"))
        self.assertContains(self.client.get(url), reverse("movies:edit", args=[self.movie.id]))

    def test_movie_form_validation(self):
        self.client.force_login(self.make_user("ed", group="Editors"))
        response = self.client.post(reverse("movies:add"), {
            "title": "inception", "description": "too short", "release_year": 1500, "category": "scifi",
            "age_rating": "13+", "featured_image": image(), "trailer_url": "https://vimeo.com/1"})
        errors = response.context["form"].errors
        for field in ("title", "description", "release_year", "trailer_url"):
            self.assertIn(field, errors)


class ReviewTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.movie = self.make_movie()
        self.url = reverse("movies:detail", args=[self.movie.id])
        self.sara = self.make_user("sara")

    def test_anonymous_cannot_post(self):
        self.client.post(self.url, {"score": 5, "text": "Amazing movie, loved it."})
        self.assertEqual(Review.objects.count(), 0)

    def test_review_is_linked_to_user_and_posting_again_edits_it(self):
        self.client.force_login(self.sara)
        self.client.post(self.url, {"score": 4, "text": "Very good, the music is great."})
        self.client.post(self.url, {"score": 2, "text": "Watched again, it was weaker."})
        review = Review.objects.get()
        self.assertEqual((review.user, review.score), (self.sara, 2))

    def test_one_review_per_user_in_the_database(self):
        Review.objects.create(movie=self.movie, user=self.sara, score=3, text="Good movie overall.")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(movie=self.movie, user=self.sara, score=4, text="Another one here.")

    def test_review_validation(self):
        self.client.force_login(self.sara)
        response = self.client.post(self.url, {"score": 9, "text": "short"})
        self.assertIn("score", response.context["review_form"].errors)
        self.assertIn("text", response.context["review_form"].errors)

    def test_only_author_or_moderator_can_delete(self):
        review = Review.objects.create(movie=self.movie, user=self.sara, score=3, text="Good movie overall.")
        delete = reverse("movies:review_delete", args=[review.id])
        self.client.force_login(self.make_user("omar"))
        self.assertEqual(self.client.post(delete).status_code, 403)
        self.client.force_login(self.make_user("mo", group="Moderators"))
        self.client.post(delete)
        self.assertFalse(Review.objects.filter(id=review.id).exists())

    def test_author_can_edit(self):
        review = Review.objects.create(movie=self.movie, user=self.sara, score=3, text="Good movie overall.")
        self.client.force_login(self.sara)
        self.client.post(reverse("movies:review_edit", args=[review.id]), {"score": 5, "text": "Even better the second time."})
        review.refresh_from_db()
        self.assertEqual(review.score, 5)


class AggregationAndFilterTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.a = self.make_movie("Alpha", "action")
        self.b = self.make_movie("Beta", "comedy")
        self.c = self.make_movie("Gamma", "horror")
        users = [self.make_user(f"u{n}") for n in range(3)]
        for user, score in zip(users, [2, 4, 5]):
            Review.objects.create(movie=self.a, user=user, score=score, text="A review text here.")
        users[0].profile.favorites.add(self.a)
        users[1].profile.favorites.add(self.a)

    def test_avg_max_count(self):
        alpha = movies_with_scores().get(id=self.a.id)
        self.assertAlmostEqual(alpha.avg_score, 11 / 3)
        self.assertEqual((alpha.max_score, alpha.review_count, alpha.favorite_count), (5, 3, 2))

    def test_multiple_categories(self):
        response = self.client.get(reverse("movies:all") + "?category=action&category=comedy")
        titles = {m.title for m in response.context["page_obj"]}
        self.assertEqual(titles, {"Alpha", "Beta"})

    def test_min_score_and_sort(self):
        response = self.client.get(reverse("movies:all") + "?min_score=3&sort=top")
        self.assertEqual([m.title for m in response.context["page_obj"]], ["Alpha"])

    def test_pagination_6_a_page_keeps_filters(self):
        for n in range(7):
            self.make_movie(f"Action {n}", "action")
        response = self.client.get(reverse("movies:all") + "?category=action")
        self.assertEqual(len(response.context["page_obj"]), 6)
        self.assertContains(response, "?category=action&amp;page=2")
        response = self.client.get(reverse("movies:all") + "?category=action&page=2")
        self.assertEqual(len(response.context["page_obj"]), 2)


class CsrfTests(SiteTestCase):
    def test_post_without_token_is_refused(self):
        movie = self.make_movie()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.make_user("sara"))
        response = client.post(reverse("movies:detail", args=[movie.id]), {"score": 5, "text": "Great movie, really."})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 0)


class TrailerTests(SiteTestCase):
    def test_the_movie_page_shows_a_trailer_file_without_loading_it(self):
        from django.core.files.base import ContentFile
        movie = self.make_movie()
        movie.trailer_file.save("inception.mp4", ContentFile(b"video"), save=True)
        page = self.client.get(reverse("movies:detail", args=[movie.id])).content.decode()
        self.assertIn('id="trailer"', page)
        self.assertIn(f'data-video="{movie.trailer_file.url}"', page)
        self.assertNotIn("youtube", page.split('id="trailer"')[1].split("</section>")[0].replace("noscript", ""))
        self.assertIn("data-play-trailer", page)

    def test_a_youtube_link_still_works(self):
        movie = self.make_movie()
        movie.trailer_url = "https://www.youtube.com/watch?v=YoHD9XEInc0"
        movie.save()
        page = self.client.get(reverse("movies:detail", args=[movie.id])).content.decode()
        self.assertIn('data-youtube="YoHD9XEInc0"', page)
        self.assertNotIn("<iframe", page)

    def test_no_trailer_no_player(self):
        movie = self.make_movie()
        page = self.client.get(reverse("movies:detail", args=[movie.id])).content.decode()
        self.assertNotIn('id="trailer"', page)
        self.assertNotIn("data-play-trailer", page)

    def test_upload_trailers_sets_the_files_and_removes_youtube(self):
        import io
        import tempfile
        import zipfile
        from pathlib import Path
        from django.core.management import call_command
        dark_knight = self.make_movie("The Dark Knight", year=2008)
        dark_knight.trailer_url = "https://www.youtube.com/watch?v=EXeTwQWrcwY"
        dark_knight.save()
        inception = self.make_movie("Inception")
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder, "trailers.zip")
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.writestr("Movie Trailers/the-dark-knight.mp4", b"joker")
                zipped.writestr("Movie Trailers/unknown-movie.mp4", b"?")
            call_command("upload_trailers", str(archive), stdout=io.StringIO(), stderr=io.StringIO())
        dark_knight.refresh_from_db()
        inception.refresh_from_db()
        self.assertEqual(dark_knight.trailer_url, "")
        self.assertRegex(dark_knight.trailer_file.name, r"^movies/trailers/the-dark-knight.*\.mp4$")
        self.assertEqual(dark_knight.trailer_file.read(), b"joker")
        self.assertFalse(inception.trailer_file)                        # no video for it: nothing changes


class LinkTrailersTests(SiteTestCase):
    """link_trailers: a new database (the server) links the movies to the trailer videos already on the storage."""

    def test_links_the_videos_already_on_the_storage(self):
        from io import StringIO

        from django.core.files.base import ContentFile
        from django.core.files.storage import default_storage
        from django.core.management import call_command

        from movies.management.commands.link_trailers import videos_by_slug

        inception = self.make_movie(title="Inception")
        knight = self.make_movie(title="The Dark Knight")
        gladiator = self.make_movie(title="Gladiator")
        default_storage.save("movies/trailers/inception.mp4", ContentFile(b"video"))
        default_storage.save("movies/trailers/the-dark-knight_AbC1234.mp4", ContentFile(b"video"))
        default_storage.save("movies/trailers/notes.txt", ContentFile(b"not a video"))

        call_command("link_trailers", stdout=StringIO())
        inception.refresh_from_db(), knight.refresh_from_db(), gladiator.refresh_from_db()
        self.assertEqual(inception.trailer_file.name, "movies/trailers/inception.mp4")
        self.assertEqual(knight.trailer_file.name, "movies/trailers/the-dark-knight_AbC1234.mp4")
        self.assertFalse(gladiator.trailer_file)                 # no video for it: nothing linked
        self.assertTrue(inception.has_trailer)

        # an exact name wins over one with Django's suffix; other files are ignored
        videos = videos_by_slug(["titanic_Xy12345.mp4", "titanic.mp4", "a.txt"])
        self.assertEqual(videos["titanic"], "titanic.mp4")
        self.assertNotIn("a", videos)
