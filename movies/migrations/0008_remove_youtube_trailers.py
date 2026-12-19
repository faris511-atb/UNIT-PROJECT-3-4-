"""Remove the YouTube trailer links that 0007 added: the trailers are video files on the cloud storage now
(python manage.py upload_trailers). A link an editor added himself is kept."""

from django.db import migrations

YOUTUBE_LINKS = [
    "https://www.youtube.com/watch?v=dCVh4lBfW-c", "https://www.youtube.com/watch?v=bLvqoHBptjg",
    "https://www.youtube.com/watch?v=v-PjgYDrg70", "https://www.youtube.com/watch?v=kVrqfYjkTdQ",
    "https://www.youtube.com/watch?v=P5ieIbInFpg", "https://www.youtube.com/watch?v=EXeTwQWrcwY",
    "https://www.youtube.com/watch?v=tcdUhdOlz9M", "https://www.youtube.com/watch?v=YoHD9XEInc0",
    "https://youtu.be/zSWdZVtXT7E", "https://youtu.be/zSWdZVtXT7E?si=yxEjYSwzBrLAfPNa",
    "https://www.youtube.com/watch?v=WR7cc5t7tv8",
]


def remove_links(apps, schema_editor):
    apps.get_model("movies", "Movie").objects.filter(trailer_url__in=YOUTUBE_LINKS).update(trailer_url="")


class Migration(migrations.Migration):
    dependencies = [("movies", "0007_movie_trailers")]
    operations = [migrations.RunPython(remove_links, migrations.RunPython.noop)]
