"""Uploaded images and videos on Cloudinary (a CDN), when CLOUDINARY_URL is set in .env.

Every ImageField / FileField of the site (movie posters, gallery, actors, the menu, profile photos, trailers) is
saved through this storage: the file goes to Cloudinary and the page uses Cloudinary's https:// link, served from its
CDN and resized / converted (f_auto, q_auto) for each browser. The database keeps only the file's name, for example
"movies/featured/inception_k3j9x2a.png", which is stored on Cloudinary as "classiccinema/movies/featured/inception_k3j9x2a".

Without CLOUDINARY_URL the site keeps the files in media/ as before (and the tests always do).
"""

import io
import posixpath
import secrets

import cloudinary
import cloudinary.api
import cloudinary.uploader
import cloudinary.utils
import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

VIDEO_TYPES = {".mp4", ".webm", ".mov", ".m4v", ".ogv"}
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".svg", ".bmp"}


def is_active() -> bool:
    return bool(settings.CLOUDINARY_URL)


def resource_type(name: str) -> str:
    extension = posixpath.splitext(name)[1].lower()
    if extension in VIDEO_TYPES:
        return "video"
    if extension in IMAGE_TYPES:
        return "image"
    return "raw"


def public_id(name: str) -> str:
    """"movies/featured/x.png" -> "classiccinema/movies/featured/x" (raw files keep their extension)."""
    name = name.replace("\\", "/").lstrip("/")
    base = name if resource_type(name) == "raw" else posixpath.splitext(name)[0]
    return f"{settings.CLOUDINARY_FOLDER}/{base}"


def upload(name: str, content, overwrite: bool = False) -> dict:
    """Upload a file object (or bytes) as `name`. With overwrite=False an existing file is kept as it is."""
    if hasattr(content, "seek"):
        content.seek(0)
    data = content.read() if hasattr(content, "read") else content
    return cloudinary.uploader.upload(io.BytesIO(data), public_id=public_id(name), resource_type=resource_type(name),
                                      overwrite=overwrite, unique_filename=False, use_filename=False,
                                      invalidate=overwrite)


def url_for(name: str) -> str:
    kind = resource_type(name)
    options = {"resource_type": kind, "type": "upload", "secure": True}
    if kind == "image" and not name.lower().endswith(".svg"):
        options.update(fetch_format="auto", quality="auto")        # WebP / AVIF and the right quality per browser
    elif kind == "video":
        options.update(quality="auto")
    if kind != "raw":
        options["format"] = posixpath.splitext(name)[1].lstrip(".").lower() or None
    return cloudinary.utils.cloudinary_url(public_id(name), **options)[0]


@deconstructible
class CloudinaryStorage(Storage):
    def _save(self, name, content):
        upload(name, content)
        return name

    def _open(self, name, mode="rb"):
        response = requests.get(url_for(name).replace("/f_auto,q_auto", ""), timeout=20)
        response.raise_for_status()
        return ContentFile(response.content, name=posixpath.basename(name))

    def get_available_name(self, name, max_length=None):
        """A short random part makes every upload's name unique, without asking Cloudinary first."""
        root, extension = posixpath.splitext(name.replace("\\", "/"))
        name = f"{root}_{secrets.token_hex(4)}{extension}"
        if max_length and len(name) > max_length:
            root = root[: max_length - len(extension) - 9]
            name = f"{root}_{secrets.token_hex(4)}{extension}"
        return name

    def exists(self, name):
        try:
            cloudinary.api.resource(public_id(name), resource_type=resource_type(name))
            return True
        except cloudinary.exceptions.NotFound:
            return False

    def delete(self, name):
        if name:
            cloudinary.uploader.destroy(public_id(name), resource_type=resource_type(name), invalidate=True)

    def size(self, name):
        info = cloudinary.api.resource(public_id(name), resource_type=resource_type(name))
        return int(info.get("bytes", 0))

    def url(self, name):
        return url_for(name)
