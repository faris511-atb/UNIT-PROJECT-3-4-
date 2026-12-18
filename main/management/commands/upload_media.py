"""python manage.py upload_media

Puts every file of the local media folder (posters, galleries, actors, menu photos, profile photos, trailers saved
before Cloudinary was set up) on Cloudinary under the same name, so the site and the emails show them from the CDN.
Files already on Cloudinary are kept as they are. Run it once after putting CLOUDINARY_URL in .env.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from main import storage as cloud


class Command(BaseCommand):
    help = "Upload the files of the local media folder to Cloudinary (same names)."

    def handle(self, *args, **options):
        if not cloud.is_active():
            raise CommandError("Set CLOUDINARY_URL in .env first (Cloudinary dashboard > API Keys).")
        root = Path(settings.MEDIA_ROOT)
        files = sorted(p for p in root.rglob("*") if p.is_file()) if root.is_dir() else []
        if not files:
            raise CommandError(f"No files in {root}: nothing to upload.")
        failed = 0
        for index, path in enumerate(files, 1):
            name = path.relative_to(root).as_posix()
            try:
                cloud.upload(name, path.read_bytes(), overwrite=False)
                self.stdout.write(f"[{index}/{len(files)}] {name}")
            except Exception as error:
                failed += 1
                self.stderr.write(f"[{index}/{len(files)}] {name}: {error}")
        self.stdout.write(self.style.SUCCESS(f"{len(files) - failed} files on Cloudinary."
                                             + (f" {failed} failed: run the command again." if failed else "")))
