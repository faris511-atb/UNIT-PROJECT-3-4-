"""The visitor's account: Django's User + a Profile (OneToOne), their favorite movies (ManyToMany)
and their bookmarks (a model with two ForeignKeys)."""

from django.conf import settings
from django.db import models

from movies.models import Movie


class Profile(models.Model):
    """One profile for one user:  user.profile  /  profile.user  (OneToOneField)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    avatar = models.ImageField(upload_to="profiles/", blank=True)
    bio = models.TextField(max_length=500, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    favorite_category = models.CharField(max_length=20, choices=Movie.Category.choices, blank=True)
    # ManyToMany: a user loves many movies, and a movie is loved by many users.
    # profile.favorites.all() -> movies,  movie.favorited_by.all() -> profiles
    favorites = models.ManyToManyField(Movie, related_name="favorited_by", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Profile of {self.user.username}"

    @property
    def display_name(self) -> str:
        return self.user.get_full_name() or self.user.username

    @property
    def initials(self) -> str:
        name = self.display_name.split()
        return "".join(part[0] for part in name[:2]).upper()


class Bookmark(models.Model):
    """A movie saved to watch later:  user.bookmarks.all()  /  movie.bookmarks.all()  (two ForeignKeys)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookmarks")
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "movie"], name="one_bookmark_per_movie")]

    def __str__(self) -> str:
        return f"{self.user.username} -> {self.movie.title}"


def get_profile(user) -> Profile:
    """The user's profile, made now if it is missing (e.g. a superuser made before this app)."""
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile
