"""The media storages: Cloudinary, and django-storages S3 (Cloudflare R2). No network: mocks and an in-memory storage."""

import io
import tempfile
from pathlib import Path
from unittest import mock

import cloudinary
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

from main import seed_media, storage
from main.testing import SiteTestCase


@override_settings(CLOUDINARY_URL="cloudinary://key:secret@democloud", CLOUDINARY_FOLDER="classiccinema",
                   MEDIA_STORAGE="cloudinary")
class CloudinaryStorageTests(SimpleTestCase):
    def setUp(self):
        cloudinary.config(cloud_name="democloud", api_key="key", api_secret="secret", secure=True)

    def test_names_and_links(self):
        self.assertEqual(storage.public_id("movies/featured/inception.png"), "classiccinema/movies/featured/inception")
        self.assertEqual(storage.resource_type("movies/trailers/x.mp4"), "video")
        url = storage.url_for("movies/featured/inception.png")
        self.assertTrue(url.startswith("https://res.cloudinary.com/democloud/image/upload/f_auto,q_auto/"))
        self.assertTrue(url.endswith("classiccinema/movies/featured/inception.png"))

    def test_save_uploads_under_a_unique_name(self):
        backend = storage.CloudinaryStorage()
        with mock.patch("cloudinary.uploader.upload") as upload:
            name = backend.save("movies/featured/inception.png", ContentFile(b"\x89PNG data"))
        self.assertRegex(name, r"^movies/featured/inception_[0-9a-f]{8}\.png$")
        self.assertEqual(upload.call_args.kwargs["public_id"], "classiccinema/" + name[:-4])
        self.assertFalse(upload.call_args.kwargs["overwrite"])

    def test_seed_images_already_on_cloudinary_are_not_uploaded_again(self):
        field = mock.MagicMock()
        with mock.patch("cloudinary.uploader.upload") as upload, \
                mock.patch.object(seed_media, "BASE", seed_media.BASE / "no-such-folder"):
            seed_media.attach(field, "movies/seed_images/posters/inception.png")
        upload.assert_not_called()                                    # the folder is not here: point to Cloudinary
        self.assertEqual(field.name, "seed/movies/seed_images/posters/inception.png")


@override_settings(CLOUDINARY_URL="cloudinary://key:secret@democloud", CLOUDINARY_FOLDER="classiccinema",
                   MEDIA_STORAGE="cloudinary")
class OldMediaTests(SimpleTestCase):
    """A database from before Cloudinary: its posters are only in the local media folder."""

    def setUp(self):
        cloudinary.config(cloud_name="democloud", api_key="key", api_secret="secret", secure=True)

    def test_upload_media_command_puts_the_media_folder_on_cloudinary(self):
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            Path(media, "actors/avatars").mkdir(parents=True)
            Path(media, "actors/avatars/a.jpg").write_bytes(b"1")
            Path(media, "movies.png").write_bytes(b"2")
            with mock.patch("cloudinary.uploader.upload") as upload:
                call_command("upload_media", stdout=io.StringIO())
        self.assertEqual(sorted(c.kwargs["public_id"] for c in upload.call_args_list),
                         ["classiccinema/actors/avatars/a", "classiccinema/movies"])
        self.assertTrue(all(c.kwargs["overwrite"] is False for c in upload.call_args_list))


class S3StorageTests(SimpleTestCase):
    """MEDIA_STORAGE=s3: django-storages' S3Storage, set up for Cloudflare R2 (classiccinema/settings.py)."""

    def storage_for(self, **values):
        from django.utils.module_loading import import_string
        from classiccinema import settings as project
        values = {"MEDIA_STORAGE": "s3", "AWS_ACCESS_KEY_ID": "key", "AWS_SECRET_ACCESS_KEY": "secret",
                  "AWS_STORAGE_BUCKET_NAME": "cinema", "AWS_S3_ENDPOINT_URL": "https://acc.r2.cloudflarestorage.com",
                  "AWS_S3_CUSTOM_DOMAIN": None, **values}
        with mock.patch.multiple(project, **values):
            config = project.media_storage()
        self.assertEqual(config["BACKEND"], "storages.backends.s3.S3Storage")
        return import_string(config["BACKEND"])(**config["OPTIONS"]), config["OPTIONS"]

    def test_r2_settings(self):
        backend, options = self.storage_for()
        self.assertIsNone(options["default_acl"])                       # R2 has no ACLs
        self.assertFalse(options["file_overwrite"])                     # a second upload gets a new name
        self.assertEqual(options["location"], "classiccinema")

    def test_public_bucket_gives_plain_links(self):
        backend, _ = self.storage_for(AWS_S3_CUSTOM_DOMAIN="pub-abc.r2.dev")
        self.assertEqual(backend.url("movies/featured/x.png"), "https://pub-abc.r2.dev/classiccinema/movies/featured/x.png")

    def test_private_bucket_gives_signed_links(self):
        backend, _ = self.storage_for()
        url = backend.url("movies/featured/x.png")
        self.assertTrue(url.startswith("https://acc.r2.cloudflarestorage.com/cinema/classiccinema/movies/featured/x.png?"))
        self.assertIn("X-Amz-Signature=", url)


@override_settings(MEDIA_STORAGE="s3",
                   STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class CopyToCloudTests(SiteTestCase):
    """upload_media and put() with any Django storage (an in-memory one stands in for the R2 bucket)."""

    def test_put_uploads_once_under_the_same_name(self):
        from django.core.files.storage import default_storage
        self.assertTrue(storage.put("seed/movies/seed_images/posters/x.jpg", b"jpg"))
        self.assertFalse(storage.put("seed/movies/seed_images/posters/x.jpg", b"other"))
        self.assertEqual(default_storage.open("seed/movies/seed_images/posters/x.jpg").read(), b"jpg")

    def test_upload_media_copies_the_files_of_the_database(self):
        from django.core.files.storage import default_storage
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            Path(media, "movies/featured").mkdir(parents=True)
            Path(media, "movies/featured/old_poster.png").write_bytes(b"poster")
            movie = self.make_movie()
            type(movie).objects.filter(id=movie.id).update(featured_image="movies/featured/old_poster.png")
            with mock.patch.object(seed_media, "available", return_value=[]):
                call_command("upload_media", stdout=io.StringIO(), stderr=io.StringIO())
        self.assertEqual(default_storage.open("movies/featured/old_poster.png").read(), b"poster")
