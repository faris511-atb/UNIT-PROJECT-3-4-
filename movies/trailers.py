"""The trailers of the site's movies: video files on the cloud storage (Cloudflare R2), not YouTube links.

The files are not in Git (too big). Put them in a folder named after each movie (the movie's slug), for example
trailers/inception.mp4, trailers/the-dark-knight.mp4, then:

    python manage.py upload_trailers trailers          (a folder, or a .zip of the folder)

Each file is uploaded to the storage (R2 with django-storages: classiccinema/movies/trailers/<slug>.mp4) and set as the
movie's trailer_file; the movie's YouTube link is removed. The Movie Details page and the 3D hall play the file.
The files must be H.264 + AAC MP4 (they play in every browser, Safari / iPhone too) with "faststart" (they start
playing while they download): see README > Trailers.
"""

from django.utils.text import slugify

VIDEO_TYPES = (".mp4", ".webm", ".m4v", ".mov")


def trailer_name(title: str) -> str:
    """ "The Dark Knight" -> "the-dark-knight" (the file name, without the extension)."""
    return slugify(title)
