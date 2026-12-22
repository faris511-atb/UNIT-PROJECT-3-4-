"""python manage.py link_trailers

Links every movie to its trailer video that is ALREADY on the storage (uploaded once with upload_trailers), without
uploading anything. For a new database (the server's PostgreSQL), where the movies exist but their trailer_file is
empty although the videos are on R2. It runs on every start (railway.json): a movie that has a trailer is skipped.

The files are in movies/trailers/ on the storage, named after the movie: inception.mp4, or inception_AbC1234.mp4
(Django adds _ and 7 letters when the same name was uploaded before).
"""

import re

from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from movies.models import Movie
from movies.trailers import VIDEO_TYPES, trailer_name

FOLDER = "movies/trailers"
SUFFIX = re.compile(r"^(?P<slug>.+)_[A-Za-z0-9]{7}$")      # inception_AbC1234 -> inception


def videos_by_slug(names: list[str]) -> dict[str, str]:
    """{"inception": "inception.mp4"}: the exact name first, otherwise one with Django's _XXXXXXX suffix."""
    videos = [n for n in sorted(names) if "." in n and "." + n.rpartition(".")[2].lower() in VIDEO_TYPES]
    found = {n.rpartition(".")[0]: n for n in videos}                 # exact names: inception.mp4
    for name in videos:
        match = SUFFIX.match(name.rpartition(".")[0])
        if match:
            found.setdefault(match["slug"], name)                     # inception_AbC1234.mp4, if no exact one
    return found


class Command(BaseCommand):
    help = "Link the movies to their trailer videos already on the storage (nothing is uploaded)"

    def handle(self, *args, **options):
        try:
            _, names = default_storage.listdir(FOLDER)
        except Exception as error:      # no folder yet (local media/) or the storage is not reachable: nothing to link
            self.stdout.write(f"No trailers on the storage ({error.__class__.__name__}): nothing linked.")
            return
        videos = videos_by_slug(names)
        linked = 0
        for movie in Movie.objects.filter(trailer_file=""):
            name = videos.get(trailer_name(movie.title))
            if name:
                movie.trailer_file.name = f"{FOLDER}/{name}"
                movie.save(update_fields=["trailer_file"])
                linked += 1
                self.stdout.write(f"- {movie.title}: {name}")
        self.stdout.write(self.style.SUCCESS(f"Done: {linked} trailers linked."))
