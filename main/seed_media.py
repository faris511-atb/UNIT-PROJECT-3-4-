"""The sample images used by the seed commands (posters, gallery, actors).

They are in the image folders (movies/seed_images, actors/seed_images). The folders are not in Git (.gitignore):
every teammate copies them once into the project. The seed commands copy each image into media/.
"""

from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import CommandError

BASE = Path(settings.BASE_DIR)
FOLDERS = ["movies/seed_images", "actors/seed_images", "food/seed_images"]
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")


def local_files() -> list[str]:
    files = []
    for folder in FOLDERS:
        root = BASE / folder
        if root.exists():
            files += [p.relative_to(BASE).as_posix() for p in root.rglob("*") if p.suffix.lower() in IMAGE_TYPES]
    return sorted(files)


def available() -> list[str]:
    """Every seed image in the local folders."""
    return local_files()


def find(folder: str, stem: str) -> str:
    """("movies/seed_images/posters", "inception") -> "movies/seed_images/posters/inception.png"."""
    files = set(available())
    for kind in IMAGE_TYPES:
        if f"{folder}/{stem}{kind}" in files:
            return f"{folder}/{stem}{kind}"
    raise CommandError(f"No sample image named {stem} in {folder}. Copy the seed_images folders into the project.")


def starting_with(folder: str, prefix: str) -> list[str]:
    return [f for f in available() if f.startswith(f"{folder}/{prefix}") and f.count("/") == folder.count("/") + 1]


def attach(field, relative: str) -> None:
    """Give an ImageField a sample image (copied into media/)."""
    local = BASE / relative
    if not local.exists():
        raise CommandError(f"{relative} is missing. Copy the seed_images folders into the project.")
    with local.open("rb") as file:
        field.save(local.name, File(file), save=False)
