"""The sample images used by the seed commands (posters, gallery, actors, the menu).

They live on Cloudinary, not in Git. seed_media.json (in Git, small) lists them. To put them on Cloudinary once, the
person who has the image folders (movies/seed_images, actors/seed_images, food/seed_images) runs:

    python manage.py upload_seed_images

After that, anyone with the same CLOUDINARY_URL can run the seed commands without the folders: the records simply
point to the files already on Cloudinary ("seed/<path>"), nothing is uploaded again.
Without CLOUDINARY_URL the seed commands still work the old way, from the local folders, into media/.
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import CommandError

from main import storage as cloud

BASE = Path(settings.BASE_DIR)
FOLDERS = ["movies/seed_images", "actors/seed_images", "food/seed_images"]
MANIFEST = BASE / "seed_media.json"
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")


def local_files() -> list[str]:
    files = []
    for folder in FOLDERS:
        root = BASE / folder
        if root.exists():
            files += [p.relative_to(BASE).as_posix() for p in root.rglob("*") if p.suffix.lower() in IMAGE_TYPES]
    return sorted(files)


def manifest() -> list[str]:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return []


def available() -> list[str]:
    """Every seed image: the local folders if they are here, else the list of what is on Cloudinary."""
    return local_files() or manifest()


def find(folder: str, stem: str) -> str:
    """("movies/seed_images/posters", "inception") -> "movies/seed_images/posters/inception.png"."""
    files = set(available())
    for kind in IMAGE_TYPES:
        if f"{folder}/{stem}{kind}" in files:
            return f"{folder}/{stem}{kind}"
    raise CommandError(f"No sample image named {stem} in {folder}. Get the seed_images folders, or set CLOUDINARY_URL "
                       f"(the images are then taken from Cloudinary, see main/seed_media.py).")


def starting_with(folder: str, prefix: str) -> list[str]:
    return [f for f in available() if f.startswith(f"{folder}/{prefix}") and f.count("/") == folder.count("/") + 1]


def attach(field, relative: str) -> None:
    """Give an ImageField a sample image. On Cloudinary: point to "seed/<path>" (uploaded once, never twice)."""
    local = BASE / relative
    if cloud.is_active():
        name = f"seed/{relative}"
        if local.exists():
            with local.open("rb") as file:
                cloud.upload(name, file, overwrite=False)
        field.name = name
        return
    if not local.exists():
        raise CommandError(f"{relative} is missing. Set CLOUDINARY_URL in .env to use the images on Cloudinary.")
    with local.open("rb") as file:
        field.save(local.name, File(file), save=False)


def write_manifest(files: list[str]) -> None:
    MANIFEST.write_text(json.dumps({"files": sorted(files)}, indent=1) + "\n", encoding="utf-8")
