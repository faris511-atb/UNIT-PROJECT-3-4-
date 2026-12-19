"""python manage.py upload_seed_images

Puts the sample images (movies/seed_images, actors/seed_images, food/seed_images) on the cloud storage once and writes
seed_media.json, the list the seed commands use when the folders are not there. Run it once with the storage keys set,
commit seed_media.json, and the image folders can then stay out of Git (see .gitignore).
"""

from django.core.management.base import BaseCommand, CommandError

from main import seed_media
from main import storage as cloud


class Command(BaseCommand):
    help = "Upload the sample images to the cloud storage (R2 / S3 or Cloudinary) and write seed_media.json."

    def handle(self, *args, **options):
        if not cloud.is_active():
            raise CommandError("Set the cloud storage keys in .env first (AWS_... for R2 / S3, or CLOUDINARY_URL).")
        files = seed_media.local_files()
        if not files:
            raise CommandError("No seed_images folders here: nothing to upload.")
        for index, relative in enumerate(files, 1):
            with (seed_media.BASE / relative).open("rb") as file:
                cloud.put(f"seed/{relative}", file)
            self.stdout.write(f"[{index}/{len(files)}] {relative}")
        seed_media.write_manifest(files)
        self.stdout.write(self.style.SUCCESS(f"{len(files)} images on the cloud storage. Commit seed_media.json."))
