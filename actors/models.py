from django.db import models


class Actor(models.Model):
    """An actor. Their movies come from Movie.cast (ManyToMany):  actor.movies.all()"""

    name = models.CharField(max_length=120)
    bio = models.TextField()
    avatar = models.ImageField(upload_to="actors/avatars/")

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
