import re

from django.conf import settings
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import translation

from actors.models import Actor
from django.utils.translation import gettext_lazy as _

FIRST_FILM_YEAR = 1888      # the oldest film that still exists
GALLERY_MAX_IMAGES = 10


class Movie(models.Model):
    class Category(models.TextChoices):
        ACTION = "action", _("Action")
        ADVENTURE = "adventure", _("Adventure")
        ANIMATION = "animation", _("Animation")
        COMEDY = "comedy", _("Comedy")
        DRAMA = "drama", _("Drama")
        HORROR = "horror", _("Horror")
        ROMANCE = "romance", _("Romance")
        SCIFI = "scifi", _("Sci-Fi")
        THRILLER = "thriller", _("Thriller")

    class AgeRating(models.TextChoices):
        # Who the movie is suitable for (not how good it is: that is the review score)
        G = "G", _("G (All ages)")
        PG = "PG", _("PG")
        AGE_13 = "13+", "13+"
        AGE_16 = "16+", "16+"
        AGE_18 = "18+", "18+"

    title = models.CharField(max_length=150)
    description = models.TextField()
    release_year = models.PositiveSmallIntegerField(validators=[MinValueValidator(FIRST_FILM_YEAR)])
    category = models.CharField(max_length=20, choices=Category.choices)
    age_rating = models.CharField(max_length=5, choices=AgeRating.choices)
    # ManyToMany: a movie has many actors, and an actor is in many movies.
    # movie.cast.all() -> its actors,  actor.movies.all() -> their movies (related_name)
    cast = models.ManyToManyField(Actor, related_name="movies", blank=True)
    featured_image = models.ImageField(upload_to="movies/featured/")
    # The trailer that plays on the screen of the 3D cinema hall: a YouTube link, or a video file (the file is used first)
    trailer_url = models.URLField(blank=True)
    trailer_file = models.FileField(upload_to="movies/trailers/", blank=True,
                                    validators=[FileExtensionValidator(["mp4", "webm", "mov", "m4v"])])
    # The AI summary of the reviews (movies/summaries.py) in English and Arabic, and how many reviews it was written from
    ai_summary = models.TextField(blank=True)
    ai_summary_ar = models.TextField(blank=True)
    ai_summary_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-release_year", "title"]

    def __str__(self) -> str:
        return self.title

    @property
    def review_summary(self) -> str:
        """The AI summary in the visitor's language (the English one if the Arabic one is missing)."""
        if translation.get_language() == "ar" and self.ai_summary_ar:
            return self.ai_summary_ar
        return self.ai_summary

    @property
    def youtube_id(self) -> str:
        """https://youtu.be/zSWdZVtXT7E?si=... or https://www.youtube.com/watch?v=zSWdZVtXT7E -> "zSWdZVtXT7E" """
        match = re.search(r"(?:youtu\.be/|v=|embed/|shorts/)([A-Za-z0-9_-]{11})", self.trailer_url or "")
        return match.group(1) if match else ""

    @property
    def has_trailer(self) -> bool:
        return bool(self.trailer_file or self.youtube_id)


class MovieImage(models.Model):
    """One image in a movie's gallery:  movie.gallery.all()"""

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="gallery")
    image = models.ImageField(upload_to="movies/gallery/")

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.movie.title} - image {self.id}"


class Review(models.Model):
    """A visitor's review of a movie:  movie.reviews.all()"""

    class Score(models.IntegerChoices):
        ONE = 1, _("1 - Bad")
        TWO = 2, _("2 - Weak")
        THREE = 3, _("3 - Good")
        FOUR = 4, _("4 - Very good")
        FIVE = 5, _("5 - Excellent")

    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="reviews")
    # ForeignKey: the user who wrote it (user.reviews.all()). Empty for the old sample reviews.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews",
                             null=True, blank=True)
    text = models.TextField()
    score = models.PositiveSmallIntegerField(
        choices=Score.choices, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]      # the newest reviews first
        constraints = [
            # One review per user for each movie (they can edit it). The old reviews without a user are not counted.
            models.UniqueConstraint(fields=["movie", "user"], condition=models.Q(user__isnull=False),
                                    name="one_review_per_user_movie"),
        ]

    def __str__(self) -> str:
        return f"{self.movie.title} - {self.score}/5"

    @property
    def author_name(self) -> str:
        if self.user_id is None:
            return "Guest"
        return self.user.get_full_name() or self.user.username

    def can_edit(self, user) -> bool:
        """The author, or anyone with the change permission (Moderators)."""
        return user.is_authenticated and (self.user_id == user.id or user.has_perm("movies.change_review"))

    def can_delete(self, user) -> bool:
        return user.is_authenticated and (self.user_id == user.id or user.has_perm("movies.delete_review"))
