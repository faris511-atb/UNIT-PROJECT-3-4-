"""Write the AI summary of the reviews of every movie (for example after seed_movies):

    python manage.py ai_summaries

Needs OPENAI_API_KEY in .env. Movies with fewer than 3 reviews are skipped.
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from movies.models import Movie
from movies.summaries import refresh_review_summary


class Command(BaseCommand):
    help = "Write the AI summary of the reviews of every movie"

    def handle(self, *args, **options):
        if not settings.OPENAI_API_KEY:
            self.stdout.write(self.style.ERROR("Put OPENAI_API_KEY in .env first."))
            return
        for movie in Movie.objects.all():
            refresh_review_summary(movie)
            movie.refresh_from_db()
            self.stdout.write(f"{movie.title}: {movie.ai_summary[:70] or '(no summary)'}")
        self.stdout.write(self.style.SUCCESS("Done."))
