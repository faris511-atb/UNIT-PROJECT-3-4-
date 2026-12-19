"""Was: give every movie a YouTube trailer link. The site now plays trailer files from the cloud storage
(python manage.py upload_trailers), so this does nothing; 0008 removes the links it added."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("movies", "0006_movie_ai_summary_ar")]
    operations = []
