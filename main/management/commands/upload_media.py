"""python manage.py upload_media

Puts every file the site uses on the cloud storage chosen in .env (MEDIA_STORAGE: R2 / S3 with django-storages, or
Cloudinary), under the same names, so nothing changes in the database:

- the files of the local media folder (saved before the cloud storage was set up),
- with R2 / S3: also every file the database points to (posters, gallery, actors, menu, profile photos, trailers)
  and the sample images of seed_media.json. They are taken from the media folder, the seed_images folders, or
  Cloudinary (CLOUDINARY_URL still in .env): this is how you move the site from Cloudinary to R2.

Files already on the storage are skipped, so it is safe to run again (for example after a network error).
"""

from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import models

from main import seed_media
from main import storage as cloud


def names_in_database() -> set[str]:
    """Every file name saved in a FileField / ImageField of any model."""
    names = set()
    for model in apps.get_models():
        for field in model._meta.get_fields():
            if isinstance(field, models.FileField):
                values = model._default_manager.exclude(**{field.name: ""}).values_list(field.name, flat=True)
                names.update(value for value in values if value)
    return names


def read_file(name: str) -> bytes | None:
    """The file's bytes from wherever it is: the media folder, the seed_images folders, or Cloudinary."""
    local = Path(settings.MEDIA_ROOT) / name
    if local.is_file():
        return local.read_bytes()
    if name.startswith("seed/"):
        seed = seed_media.BASE / name.removeprefix("seed/")
        if seed.is_file():
            return seed.read_bytes()
    if settings.CLOUDINARY_URL and cloud.mode() != "cloudinary":
        return cloud.cloudinary_original(name)
    return None


class Command(BaseCommand):
    help = "Put the media folder (and, for R2 / S3, every file of the database) on the cloud storage, same names."

    def handle(self, *args, **options):
        if not cloud.is_active():
            raise CommandError("Set the cloud storage keys in .env first: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, "
                               "AWS_STORAGE_BUCKET_NAME and AWS_S3_ENDPOINT_URL (Cloudflare R2), or CLOUDINARY_URL.")
        root = Path(settings.MEDIA_ROOT)
        names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} if root.is_dir() else set()
        if cloud.mode() == "s3":
            names |= names_in_database()
            names |= {f"seed/{relative}" for relative in seed_media.available()}
        if not names:
            raise CommandError("No files to upload.")

        self.stdout.write(f"Storage: {cloud.mode()} - {len(names)} files")
        uploaded = skipped = missing = failed = 0
        for index, name in enumerate(sorted(names), 1):
            step = f"[{index}/{len(names)}] {name}"
            try:
                if cloud.mode() == "s3" and cloud.default_storage.exists(name):
                    skipped += 1
                    continue
                data = read_file(name)
                if data is None:
                    missing += 1
                    self.stderr.write(f"{step}: not found (not in media/, the seed folders or Cloudinary)")
                    continue
                if cloud.put(name, data):
                    uploaded += 1
                    self.stdout.write(f"{step} ({len(data) / 1024 / 1024:.1f} MB)")
                else:
                    skipped += 1
            except Exception as error:
                failed += 1
                self.stderr.write(f"{step}: {error}")
        self.stdout.write(self.style.SUCCESS(
            f"Uploaded {uploaded}, already there {skipped}."
            + (f" Not found {missing}." if missing else "")
            + (f" {failed} failed: run the command again." if failed else "")))
