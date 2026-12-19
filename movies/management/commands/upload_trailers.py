"""python manage.py upload_trailers <folder or .zip> [--replace]

Uploads a trailer video for every movie found in the folder (file named after the movie: inception.mp4,
the-dark-knight.mp4 ...) to the site's storage (Cloudflare R2 with django-storages, MEDIA_STORAGE=s3) and sets it as
the movie's trailer_file. The movie's YouTube link is removed, so the site plays the file only.
A movie that already has a trailer file is skipped (use --replace to upload it again).
"""

import tempfile
import zipfile
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from main import storage as cloud
from movies.models import Movie
from movies.trailers import VIDEO_TYPES, trailer_name


def find_videos(folder: Path) -> dict[str, Path]:
    """{"inception": Path(".../inception.mp4"), ...}, from the folder and its subfolders."""
    videos = {}
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix.lower() in VIDEO_TYPES and not path.name.startswith("."):
            videos.setdefault(trailer_name(path.stem), path)
    return videos


class Command(BaseCommand):
    help = "Upload the trailer videos (one file per movie, named after it) to the storage and use them on the site."

    def add_arguments(self, parser):
        parser.add_argument("source", nargs="?", default="trailers", help="A folder of videos, or a .zip of it.")
        parser.add_argument("--replace", action="store_true", help="Upload again for movies that have a trailer file.")

    def handle(self, *args, source, replace, **options):
        source = Path(source).expanduser()
        if not source.exists():
            raise CommandError(f"{source} not found.")
        if not cloud.is_active():
            self.stdout.write(self.style.WARNING("No cloud storage in .env: the videos are saved in the media folder."))
        with tempfile.TemporaryDirectory() as unpacked:
            if source.is_file() and source.suffix.lower() == ".zip":
                with zipfile.ZipFile(source) as archive:
                    archive.extractall(unpacked)
                folder = Path(unpacked)
            else:
                folder = source
            self.upload(find_videos(folder), replace)

    def upload(self, videos: dict[str, Path], replace: bool):
        if not videos:
            raise CommandError("No videos found (mp4, webm, m4v, mov).")
        done = 0
        for movie in Movie.objects.order_by("title"):
            video = videos.pop(trailer_name(movie.title), None)
            if video is None:
                self.stdout.write(f"- {movie.title}: no video ({trailer_name(movie.title)}.mp4)")
                continue
            if movie.trailer_file and not replace:
                if movie.trailer_url:
                    Movie.objects.filter(id=movie.id).update(trailer_url="")
                self.stdout.write(f"- {movie.title}: already has a trailer file")
                continue
            old = movie.trailer_file.name
            self.stdout.write(f"  {movie.title}: uploading {video.stat().st_size / 1024 / 1024:.1f} MB ...")
            with video.open("rb") as file:
                movie.trailer_file.save(f"{trailer_name(movie.title)}{video.suffix.lower()}", File(file), save=False)
            movie.trailer_url = ""                                  # no YouTube: the site plays the file
            movie.save(update_fields=["trailer_file", "trailer_url"])
            if old and old != movie.trailer_file.name:
                movie.trailer_file.storage.delete(old)
            done += 1
            self.stdout.write(self.style.SUCCESS(f"+ {movie.title}: {movie.trailer_file.name}"))
        for name, video in sorted(videos.items()):
            self.stderr.write(f"? {video.name}: no movie named like it")
        self.stdout.write(self.style.SUCCESS(f"{done} trailers uploaded."))
